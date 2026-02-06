#!/usr/bin/env python3
"""
Build assignee email lookup table from Punch List data.
Extracts assignee name + company → email mappings from punch list items
and saves to assignee_email_lookup.json for use by Observations.
"""
import os
import sys
import json

# Add paths to import punch list extractor functions
PUNCH_LIST_PATH = os.path.expanduser("~/Projects/DEC/Deficiency_List_Dashboard/Deficiency_List_Backend")
if os.path.exists(PUNCH_LIST_PATH):
    sys.path.append(PUNCH_LIST_PATH)
    try:
        # Import from punch list script
        from pull_punch_list_items import (
            ensure_access_token,
            list_punch_list_items,
            extract_assignee_emails,
            extract_company_names,
            COMPANY_ID,
            PROJECT_ID,
        )
    except ImportError as e:
        print(f"❌ Failed to import from punch list script: {e}")
        print(f"   Make sure {PUNCH_LIST_PATH} exists and contains pull_punch_list_items.py")
        sys.exit(1)
else:
    print(f"❌ Punch list backend path not found: {PUNCH_LIST_PATH}")
    sys.exit(1)

def normalize_key(name: str, company: str) -> str:
    """Normalize lookup key: name|company (lowercase, stripped)."""
    name_norm = name.strip().lower() if name else ""
    company_norm = company.strip().lower() if company else ""
    return f"{name_norm}|{company_norm}"

def build_assignee_email_lookup(tokens: dict, project_id: str) -> dict:
    """
    Build assignee email lookup from punch list items.
    Returns dict mapping normalized "name|company" keys to email addresses.
    """
    lookup = {}
    
    print("📥 Fetching punch list items...")
    raw_items = list_punch_list_items(tokens, project_id)
    print(f"✅ Fetched {len(raw_items)} punch list item(s)\n")
    
    print("🔍 Extracting assignee emails from assignments...")
    processed_count = 0
    for item in raw_items:
        assignments = item.get('assignments', [])
        if not assignments:
            continue
        
        # For each assignment, extract name, company, and email
        for assignment in assignments:
            # Get login_information (this is where name and email are)
            login_info = assignment.get('login_information') or assignment.get('assignee') or assignment.get('user')
            if not login_info:
                continue
            
            # Get assignee name from login_information
            assignee_name = login_info.get('name', '')
            if not assignee_name:
                continue
            
            # Get email from login_information
            email = login_info.get('login') or login_info.get('email', '')
            if not email or '@' not in email:
                continue
            
            # Get company from assignment vendor
            vendor = assignment.get('vendor', {})
            company = vendor.get('name', '') if isinstance(vendor, dict) else ''
            
            # Build normalized lookup key
            key = normalize_key(assignee_name, company)
            lookup[key] = email
            processed_count += 1
            
            # Also store without company (in case company is missing in observations)
            if company:
                key_no_company = normalize_key(assignee_name, "")
                if key_no_company not in lookup:
                    lookup[key_no_company] = email
                    processed_count += 1
    
    print(f"   Processed {processed_count} assignment(s)")
    
    return lookup

def main():
    print("=" * 80)
    print("Building Assignee Email Lookup from Punch List Data")
    print("=" * 80)
    
    # Get tokens
    try:
        tokens = ensure_access_token()
        print("✅ Authentication successful\n")
    except Exception as e:
        print(f"❌ Authentication failed: {e}")
        sys.exit(1)
    
    # Build lookup
    try:
        lookup = build_assignee_email_lookup(tokens, PROJECT_ID)
        print(f"\n✅ Built lookup table with {len(lookup)} assignee email mapping(s)\n")
        
        # Show sample entries
        print("📋 Sample lookup entries (first 5):")
        print("-" * 80)
        for i, (key, email) in enumerate(list(lookup.items())[:5], 1):
            name, company = key.split('|', 1) if '|' in key else (key, '')
            print(f"{i}. {name} ({company}) → {email}")
        
        # Save to JSON
        output_file = "assignee_email_lookup.json"
        output_data = {
            "source": "punch_list_items",
            "total_mappings": len(lookup),
            "lookup": lookup
        }
        
        with open(output_file, 'w') as f:
            json.dump(output_data, f, indent=2)
        
        print(f"\n💾 Saved lookup table to {output_file}")
        print(f"   Total mappings: {len(lookup)}")
        print("\n✅ Done! This lookup can now be used by the Observations script.")
        
    except Exception as e:
        print(f"❌ Error building lookup: {e}")
        import traceback
        traceback.print_exc()
        sys.exit(1)

if __name__ == "__main__":
    main()
