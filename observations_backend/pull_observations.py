#!/usr/bin/env python3
"""
Pull observations from Procore API.
Similar structure to pull_punch_list_items.py but for observations.
"""
import os
import sys
import json
import time
import re
from datetime import date, datetime, timedelta, timezone
from typing import List, Dict, Optional
from urllib.parse import quote, urlencode

import requests
from dateutil import parser as dt_parser

# Import auth manager from RFI project
# Use shared token location - same as RFI Dashboard and Deficiency List Dashboard
SHARED_TOKENS_PATH = os.path.expanduser("~/Projects/DEC/Pull_RFI_related_to_drawings/tokens.json")
TOKENS_PATH = os.getenv("TOKENS_PATH") or SHARED_TOKENS_PATH
os.environ['TOKENS_PATH'] = TOKENS_PATH

# Add RFI_Python_Data_Extraction to path to import auth_manager
RFI_PYTHON_PATH = os.path.expanduser("~/Projects/DEC/RFI_Python_Data_Extraction")
sys.path.append(RFI_PYTHON_PATH)
from auth_manager_refresh_only import ensure_access_token

# ----------------------- Config -----------------------
COMPANY_ID = os.getenv("PROCORE_COMPANY_ID") or "598134325680979"
PROJECT_ID = os.getenv("PROCORE_PROJECT_ID") or "598134325936838"

# REST API
REST_BASE = "https://api.procore.com/rest/v1.0"

# Team CC list for email reminders (same as punch list)
TEAM_CC_EMAILS = [
    "gsilvat@domacoencocorp.com",
    "mcrow@domacoencocorp.com",
    "ddurocher@domacoencocorp.com",
    "mkimbler@domacoencocorp.com",
    "gpeters@domacoencocorp.com",
]

OUTPUT_JSON = os.getenv("OUTPUT_JSON", "observations.json")

# ----------------------- HTTP helpers -----------------------
def auth_headers(tokens: dict) -> dict:
    return {
        "Authorization": f"Bearer {tokens['access_token']}",
        "Procore-Company-Id": str(COMPANY_ID),
        "Accept": "application/json",
    }

def list_observations(tokens: dict, project_id: str, per_page: int = 100) -> list:
    """
    Fetch all observations from Procore API.
    Uses the REST API endpoint: /rest/v1.0/observations/items
    """
    items = []
    page = 1
    
    # Use the correct endpoint
    endpoint = f"{REST_BASE}/observations/items"
    
    print(f"✓ Using endpoint: {endpoint}")
    
    # Fetch all pages
    while True:
        params = {
            "project_id": project_id,
            "per_page": per_page,
            "page": page
        }
        
        r = requests.get(endpoint, headers=auth_headers(tokens), params=params, timeout=60)
        
        if r.status_code == 401:
            tokens = ensure_access_token()
            r = requests.get(endpoint, headers=auth_headers(tokens), params=params, timeout=60)
        
        r.raise_for_status()
        batch = r.json()
        
        if not batch or (isinstance(batch, list) and len(batch) == 0):
            break
        
        if isinstance(batch, list):
            items.extend(batch)
        elif isinstance(batch, dict) and 'data' in batch:
            items.extend(batch['data'])
        else:
            break
        
        # Check pagination
        link = r.headers.get("Link", "")
        total = int(r.headers.get("total", "0") or "0")
        per = int(r.headers.get("per-page", str(per_page)) or str(per_page))
        
        if 'rel="next"' in link:
            page += 1
        elif total and len(items) < total:
            page += 1
        else:
            break
        
        time.sleep(0.2)  # Be polite to API
    
    return items

def calculate_days_late(due_date_str: Optional[str], status: str) -> int:
    """Calculate days late for an observation."""
    if not due_date_str or status in ["closed", "Closed", "Resolved"]:
        return 0
    
    try:
        due_date = dt_parser.parse(due_date_str).date() if isinstance(due_date_str, str) else due_date_str
        if isinstance(due_date, str):
            due_date = dt_parser.parse(due_date).date()
        
        today = date.today()
        if due_date >= today:
            return 0
        
        delta = today - due_date
        return max(0, delta.days)
    except Exception:
        return 0

def calculate_days_in_court(date_notified: Optional[str], created_at: Optional[str]) -> int:
    """
    Calculate days in court (days since assignment notification or creation).
    Uses date_notified if available, otherwise falls back to created_at.
    """
    # Use date_notified if available (when assignee was notified)
    earliest_date = None
    
    if date_notified:
        try:
            earliest_date = dt_parser.parse(date_notified).date()
        except Exception:
            pass
    
    # Fallback to created_at if no date_notified
    if earliest_date is None and created_at:
        try:
            earliest_date = dt_parser.parse(created_at).date()
        except Exception:
            pass
    
    if earliest_date is None:
        return 0
    
    today = date.today()
    delta = today - earliest_date
    return max(0, delta.days)

def extract_assignee_name(assignee: Optional[Dict]) -> str:
    """Extract assignee name from assignee object."""
    if not assignee:
        return ""
    
    name = assignee.get('name', '')
    vendor = assignee.get('vendor', {})
    company = vendor.get('name', '') if isinstance(vendor, dict) else ''
    
    if name:
        if company:
            return f"{name} ({company})"
        else:
            return name
    
    return ""

def extract_company_name(assignee: Optional[Dict]) -> str:
    """Extract company name from assignee object."""
    if not assignee:
        return ""
    
    vendor = assignee.get('vendor', {})
    if isinstance(vendor, dict):
        company = vendor.get('name', '')
        if company:
            return company
    
    return ""

def fetch_project_directory_users(tokens: dict, project_id: str) -> Dict[str, str]:
    """
    Fetch all users from project directory and create a name->email mapping.
    Returns a dictionary mapping user names to their email addresses.
    """
    user_map = {}
    page = 1
    per_page = 100
    
    # Try multiple possible directory endpoints
    endpoints_to_try = [
        f"{REST_BASE}/projects/{project_id}/directory/groups/users",  # Based on web URL pattern
        f"{REST_BASE}/projects/{project_id}/directory/users",
        f"{REST_BASE}/directory/users",  # Company-level directory
    ]
    
    endpoint = None
    for ep in endpoints_to_try:
        try:
            # Test with a small page first
            test_params = {"per_page": 1, "page": 1}
            if "/projects/" in ep:
                test_params["project_id"] = project_id
            
            test_r = requests.get(ep, headers=auth_headers(tokens), params=test_params, timeout=30)
            if test_r.status_code == 401:
                tokens = ensure_access_token()
                test_r = requests.get(ep, headers=auth_headers(tokens), params=test_params, timeout=30)
            
            print(f"   Testing {ep}: status {test_r.status_code}")
            if test_r.status_code == 200:
                # Check if response has data
                test_data = test_r.json()
                print(f"   Response type: {type(test_data)}, keys: {list(test_data.keys()) if isinstance(test_data, dict) else 'list'}")
                if (isinstance(test_data, list) and len(test_data) > 0) or (isinstance(test_data, dict) and test_data.get('data')):
                    endpoint = ep
                    print(f"✓ Found working directory endpoint: {endpoint}")
                    break
            elif test_r.status_code != 404:
                # Log non-404 errors for debugging
                print(f"   Error response: {test_r.text[:200]}")
        except Exception as e:
            print(f"   Exception testing {ep}: {e}")
            continue
    
    if not endpoint:
        print(f"⚠️  Warning: Could not find working directory endpoint (tried {len(endpoints_to_try)} endpoints)")
        print(f"   Email lookup will fall back to created_by email")
        return {}
    
    try:
        while True:
            params = {
                "per_page": per_page,
                "page": page
            }
            # Add project_id if endpoint requires it
            if "/projects/" in endpoint:
                params["project_id"] = project_id
            
            r = requests.get(endpoint, headers=auth_headers(tokens), params=params, timeout=60)
            
            if r.status_code == 401:
                tokens = ensure_access_token()
                r = requests.get(endpoint, headers=auth_headers(tokens), params=params, timeout=60)
            
            if r.status_code != 200:
                if page == 1:  # Only warn on first page
                    print(f"⚠️  Warning: Could not fetch directory users (status {r.status_code})")
                break
            
            batch = r.json()
            
            # Debug: Save first batch to see structure
            if page == 1:
                print(f"   First batch structure: type={type(batch)}")
                if isinstance(batch, dict):
                    print(f"   Batch keys: {list(batch.keys())}")
                    if 'data' in batch and len(batch['data']) > 0:
                        print(f"   First user keys: {list(batch['data'][0].keys())}")
                        print(f"   First user sample: {json.dumps(batch['data'][0], indent=2)[:500]}")
                elif isinstance(batch, list) and len(batch) > 0:
                    print(f"   First user keys: {list(batch[0].keys())}")
                    print(f"   First user sample: {json.dumps(batch[0], indent=2)[:500]}")
            
            if not batch or (isinstance(batch, list) and len(batch) == 0):
                break
            
            users = batch if isinstance(batch, list) else (batch.get('data', []) if isinstance(batch, dict) else [])
            
            print(f"   Processing {len(users)} users from page {page}")
            
            for user in users:
                name = user.get('name', '')
                # Try multiple possible email fields
                email = (user.get('login') or 
                        user.get('email') or 
                        user.get('email_address') or
                        user.get('login_information', {}).get('login') if isinstance(user.get('login_information'), dict) else None)
                
                if name and email and '@' in email:
                    # Store both exact name and name with company for matching
                    user_map[name] = email
                    # Also try with company name if available
                    company = user.get('company_name', '') or (user.get('vendor', {}).get('name', '') if isinstance(user.get('vendor'), dict) else '')
                    if company:
                        user_map[f"{name} ({company})"] = email
                elif name:
                    # Debug: log users without email
                    if page == 1 and len(user_map) < 3:
                        print(f"   User '{name}' has no email field. Available keys: {list(user.keys())}")
            
            # Check pagination
            link = r.headers.get("Link", "")
            total = int(r.headers.get("total", "0") or "0")
            
            if 'rel="next"' in link:
                page += 1
            elif total and len(user_map) < total:
                page += 1
            else:
                break
            
            time.sleep(0.2)
    
    except Exception as e:
        print(f"⚠️  Warning: Error fetching directory users: {e}")
    
    return user_map

def fetch_user_email(tokens: dict, user_id: int, project_id: str = None) -> str:
    """
    Fetch user email from Procore API by user ID.
    Tries company-level endpoint first, then project-level if available.
    Returns empty string if not found or on error.
    """
    # Try company-level users endpoint first
    endpoints_to_try = [f"{REST_BASE}/users/{user_id}"]
    
    # Also try project-level directory/users endpoint if project_id provided
    if project_id:
        endpoints_to_try.append(f"{REST_BASE}/projects/{project_id}/directory/users/{user_id}")
        endpoints_to_try.append(f"{REST_BASE}/projects/{project_id}/users/{user_id}")
    
    for endpoint in endpoints_to_try:
        try:
            r = requests.get(endpoint, headers=auth_headers(tokens), timeout=30)
            
            if r.status_code == 401:
                tokens = ensure_access_token()
                r = requests.get(endpoint, headers=auth_headers(tokens), timeout=30)
            
            if r.status_code == 200:
                user_data = r.json()
                # Check various possible email fields
                email = (user_data.get('login') or 
                        user_data.get('email') or 
                        user_data.get('email_address') or
                        user_data.get('login_information', {}).get('login') if isinstance(user_data.get('login_information'), dict) else None)
                if email and '@' in email:
                    return email
            elif r.status_code == 404:
                # Try next endpoint
                continue
            else:
                # Debug: log non-200 responses for troubleshooting
                print(f"⚠️  Warning: Failed to fetch user {user_id} email from {endpoint} (status {r.status_code})")
        except Exception as e:
            # Try next endpoint on error
            continue
    
    return ""

def extract_assignee_name_only(assignee_name_with_company: str) -> str:
    """
    Extract just the name from assignee string, removing company part in parentheses.
    Example: "Sai Kunchanapalli (Electrical Industrial Co.)" -> "Sai Kunchanapalli"
    """
    if not assignee_name_with_company:
        return ""
    
    # Remove company part in parentheses if present
    # Pattern: "Name (Company)" -> "Name"
    name = assignee_name_with_company.strip()
    if "(" in name and ")" in name:
        # Find the last opening parenthesis and remove everything from there
        last_open = name.rfind("(")
        if last_open > 0:
            name = name[:last_open].strip()
    
    return name

def normalize_lookup_key(name: str, company: str) -> str:
    """Normalize lookup key: name|company (lowercase, stripped)."""
    name_norm = name.strip().lower() if name else ""
    company_norm = company.strip().lower() if company else ""
    return f"{name_norm}|{company_norm}"

def extract_assignee_emails(item: Dict, assignee_email_lookup: Dict[str, str] = None) -> List[str]:
    """
    Extract email addresses from observation item using Punch List lookup.
    Since observations don't include email in assignee object (unlike punch list),
    we look up the assignee name + company in the Punch List email lookup table.
    """
    emails = []
    
    # First, check if there's an assignments array (like punch list items)
    assignments = item.get('assignments', [])
    if assignments:
        for assignment in assignments:
            # The API returns login_information directly in assignments
            login_info = assignment.get('login_information') or assignment.get('assignee') or assignment.get('user')
            if login_info:
                email = login_info.get('login') or login_info.get('email', '')
                if email and '@' in email:
                    emails.append(email)
        return emails
    
    # If no assignments array, try assignee object and look up in Punch List lookup
    assignee = item.get('assignee')
    if assignee and assignee_email_lookup:
        assignee_name = assignee.get('name', '')
        vendor = assignee.get('vendor', {})
        company = vendor.get('name', '') if isinstance(vendor, dict) else ''
        
        if assignee_name:
            # Try lookup with company first
            if company:
                key_with_company = normalize_lookup_key(assignee_name, company)
                if key_with_company in assignee_email_lookup:
                    email = assignee_email_lookup[key_with_company]
                    if email and '@' in email:
                        emails.append(email)
                        return emails
            
            # Fallback: try lookup without company
            key_no_company = normalize_lookup_key(assignee_name, "")
            if key_no_company in assignee_email_lookup:
                email = assignee_email_lookup[key_no_company]
                if email and '@' in email:
                    emails.append(email)
                    return emails
            
            # Debug: log when lookup fails for specific items
            item_number = item.get('number', '')
            if item_number == '65':
                print(f"⚠️  DEBUG: Could not find email for item {item_number}")
                print(f"   Assignee name: '{assignee_name}'")
                print(f"   Company: '{company}'")
                print(f"   Key with company: '{normalize_lookup_key(assignee_name, company)}'")
                print(f"   Key without company: '{normalize_lookup_key(assignee_name, '')}'")
                # Show some sample keys from lookup
                sample_keys = [k for k in assignee_email_lookup.keys() if "sai" in k.lower()][:3]
                print(f"   Sample matching keys in lookup: {sample_keys}")
    
    return emails

def build_item_link(company_id: str, project_id: str, item_id: int) -> str:
    """Build Procore link to observation item."""
    return f"https://us02.procore.com/webclients/host/companies/{company_id}/projects/{project_id}/tools/observations/details/{item_id}"

def load_assignee_email_lookup() -> Dict[str, str]:
    """
    Load assignee email lookup from Punch List data.
    Returns empty dict if file doesn't exist.
    """
    lookup_file = "assignee_email_lookup.json"
    try:
        with open(lookup_file, 'r') as f:
            data = json.load(f)
            lookup = data.get('lookup', {})
            print(f"✅ Loaded {len(lookup)} assignee email mapping(s) from {lookup_file}")
            return lookup
    except FileNotFoundError:
        print(f"⚠️  Warning: {lookup_file} not found. Run build_assignee_email_lookup.py first.")
        return {}
    except Exception as e:
        print(f"⚠️  Warning: Failed to load {lookup_file}: {e}")
        return {}

def build_mailto_link(item: Dict, project_id: str, assignee_email_lookup: Dict[str, str] = None) -> str:
    """Build mailto link for email reminder."""
    # Extract assignee emails using Punch List lookup
    assignee_emails = extract_assignee_emails(item, assignee_email_lookup)
    
    item_number = item.get('number', '') or str(item.get('id', ''))
    name = item.get('name') or 'Observation'
    due_date = item.get('due_date', '')
    days_in_court = calculate_days_in_court(item.get('date_notified'), item.get('created_at'))
    link = build_item_link(COMPANY_ID, project_id, item.get('id', 0))
    
    # Extract company name for greeting
    assignee = item.get('assignee')
    company_name = extract_company_name(assignee)
    # Also check assignments array for company names
    assignments = item.get('assignments', [])
    if assignments and not company_name:
        companies = set()
        for assignment in assignments:
            vendor = assignment.get('vendor', {})
            if isinstance(vendor, dict):
                company = vendor.get('name', '')
                if company:
                    companies.add(company)
        if companies:
            company_name = "; ".join(sorted(companies))
    
    greeting = f"Hi {company_name}" if company_name else "Hi"
    
    subject = f"Observation {item_number}: {name} — Required documentation"
    body = f"""{greeting},

Reminder for this observation. It has been in your court for {days_in_court} days.
Due date: {due_date}

Item link: {link}

Please upload the required documentation to close this observation.
If something is preventing you from completing the item, please let us know and provide an expected timeline.

Thank you,"""
    
    to_part = ";".join(assignee_emails) if assignee_emails else ""
    cc_part = ";".join(TEAM_CC_EMAILS)
    
    # Use quote() instead of urlencode() to encode spaces as %20 instead of +
    params = urlencode({
        'cc': cc_part,
        'subject': subject,
        'body': body
    }, quote_via=quote)
    
    return f"mailto:{to_part}?{params}" if to_part else f"mailto:?{params}"

def process_observations(raw_items: List[Dict], project_id: str, assignee_email_lookup: Dict[str, str] = None) -> List[Dict]:
    """Process raw observations into dashboard format."""
    processed = []
    
    for item in raw_items:
        # Skip closed observations
        closed_at = item.get('closed_at')
        status = item.get('status', '').lower()
        if closed_at or status == 'closed':
            continue
        
        assignee = item.get('assignee')
        
        # Extract description text (remove HTML tags if present)
        description = item.get('description', '')
        if description and '<' in description:
            # Simple HTML tag removal
            description = re.sub(r'<[^>]+>', '', description).strip()
        
        processed_item = {
            'id': str(item.get('id', '')),
            'number': str(item.get('number', '') or item.get('id', '')),
            'name': item.get('name') or description or 'Observation',
            'status': item.get('status', ''),
            'assignee': extract_assignee_name(assignee),
            'due_date': item.get('due_date', ''),
            'days_late': calculate_days_late(item.get('due_date'), item.get('status', '')),
            'days_in_court': calculate_days_in_court(item.get('date_notified'), item.get('created_at')),
            'link': build_item_link(COMPANY_ID, project_id, item.get('id', 0)),
            'mailto_reminder': build_mailto_link(item, project_id, assignee_email_lookup),
        }
        
        processed.append(processed_item)
    
    return processed

def main():
    """Main function to pull and process observations."""
    print("=" * 80)
    print("Pulling Observations from Procore API")
    print("=" * 80)
    
    # Get tokens
    try:
        tokens = ensure_access_token()
        print("✅ Authentication successful\n")
    except Exception as e:
        print(f"❌ Authentication failed: {e}")
        sys.exit(1)
    
    # Fetch observations
    try:
        print(f"📥 Fetching observations for project {PROJECT_ID}...")
        raw_items = list_observations(tokens, PROJECT_ID)
        print(f"✅ Fetched {len(raw_items)} observation(s) from API\n")
    except Exception as e:
        print(f"❌ Failed to fetch observations: {e}")
        import traceback
        traceback.print_exc()
        sys.exit(1)
    
    # Load assignee email lookup from Punch List data
    print("📇 Loading assignee email lookup from Punch List data...")
    assignee_email_lookup = load_assignee_email_lookup()
    print()
    
    # Process observations
    try:
        print("🔄 Processing observations...")
        processed = process_observations(raw_items, PROJECT_ID, assignee_email_lookup)
        print(f"✅ Processed {len(processed)} open observation(s)\n")
    except Exception as e:
        print(f"❌ Failed to process observations: {e}")
        import traceback
        traceback.print_exc()
        sys.exit(1)
    
    # Save to JSON
    try:
        output_data = {
            "rows": processed,
            "lastUpdated": datetime.now(timezone.utc).isoformat()
        }
        
        with open(OUTPUT_JSON, 'w') as f:
            json.dump(output_data, f, indent=2, default=str)
        
        print(f"💾 Saved {len(processed)} observation(s) to {OUTPUT_JSON}")
        print(f"📊 Summary:")
        print(f"   - Total fetched: {len(raw_items)}")
        print(f"   - Open observations: {len(processed)}")
        print(f"   - Closed (filtered out): {len(raw_items) - len(processed)}")
        
    except Exception as e:
        print(f"❌ Failed to save observations: {e}")
        import traceback
        traceback.print_exc()
        sys.exit(1)

if __name__ == "__main__":
    main()
