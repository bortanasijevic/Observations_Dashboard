#!/usr/bin/env python3
"""
FastAPI wrapper for Observations extractor.
Serves observation data and provides endpoints for refresh.
"""
import os
import json
import subprocess
from datetime import datetime
from pathlib import Path
from typing import Optional

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel

# Auto-load environment variables
try:
    from dotenv import load_dotenv
    load_dotenv()
except Exception:
    pass

# Configuration
OBSERVATIONS_JSON_PATH = os.getenv("OBSERVATIONS_JSON_PATH", "./observations.json")
EXTRACTOR_CMD = os.getenv("EXTRACTOR_CMD", "python pull_observations.py")
LOOKUP_BUILDER_CMD = os.getenv("LOOKUP_BUILDER_CMD", "python build_assignee_email_lookup.py")

# Initialize FastAPI
app = FastAPI(title="Observations API", version="1.0.0")

# CORS for local development
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:3000", "http://localhost:3001"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Startup event: Build assignee email lookup on server start
@app.on_event("startup")
async def startup_event():
    """
    Automatically build assignee email lookup table when server starts.
    This ensures the lookup is always up-to-date when the server runs.
    """
    try:
        repo_root = Path(__file__).parent.parent.absolute()
        lookup_script = repo_root / "build_assignee_email_lookup.py"
        
        if not lookup_script.exists():
            print(f"⚠️  Lookup builder script not found: {lookup_script}")
            print("   Email lookup will not be available until refresh is triggered.")
            return
        
        print("🔄 Building assignee email lookup table on startup...")
        result = subprocess.run(
            LOOKUP_BUILDER_CMD,
            shell=True,
            cwd=str(repo_root),
            capture_output=True,
            text=True,
            timeout=120  # 2 minute timeout
        )
        
        if result.returncode == 0:
            print("✅ Assignee email lookup table built successfully")
        else:
            print(f"⚠️  Lookup builder completed with warnings (exit code {result.returncode})")
            if result.stderr:
                print(f"   Error output: {result.stderr[:200]}")
    except subprocess.TimeoutExpired:
        print("⚠️  Lookup builder timed out (server will continue)")
    except Exception as e:
        print(f"⚠️  Failed to build lookup on startup: {e}")
        print("   Server will continue, but email lookup may be stale until refresh")

# Pydantic models
class RefreshResponse(BaseModel):
    ok: bool
    refreshedAt: str
    stderr: Optional[str] = None

# Endpoints
@app.get("/health")
def health():
    """Health check endpoint."""
    return {"ok": True}

@app.get("/observations")
def get_observations():
    """
    Load observation data from JSON file.
    """
    try:
        json_path = Path(OBSERVATIONS_JSON_PATH)
        
        if not json_path.exists():
            raise HTTPException(
                status_code=404, 
                detail=f"Observations data not found at {OBSERVATIONS_JSON_PATH}"
            )
        
        # Get file modification time for lastUpdated
        mtime = json_path.stat().st_mtime
        last_updated = datetime.fromtimestamp(mtime).isoformat()
        
        # Load and parse JSON
        with open(json_path, 'r') as f:
            data = json.load(f)
        
        # Return data as-is (should already be in correct format)
        rows = data.get('rows', [])
        
        return {
            "rows": rows,
            "lastUpdated": data.get('lastUpdated', last_updated)
        }
        
    except json.JSONDecodeError as e:
        raise HTTPException(
            status_code=500,
            detail=f"Failed to parse observations JSON: {str(e)}"
        )
    except Exception as e:
        raise HTTPException(
            status_code=500,
            detail=f"Error loading observations data: {str(e)}"
        )

@app.post("/observations/refresh")
def refresh_observations():
    """
    Run the extractor to regenerate observations.json.
    First builds the assignee email lookup, then pulls observations.
    Returns success status and timestamp or error details.
    """
    try:
        # Determine working directory (repo root)
        repo_root = Path(__file__).parent.parent.absolute()
        
        # Step 1: Build assignee email lookup first
        lookup_script = repo_root / "build_assignee_email_lookup.py"
        if lookup_script.exists():
            print("🔄 Building assignee email lookup table...")
            lookup_result = subprocess.run(
                LOOKUP_BUILDER_CMD,
                shell=True,
                cwd=str(repo_root),
                capture_output=True,
                text=True,
                timeout=120  # 2 minute timeout
            )
            
            if lookup_result.returncode != 0:
                # Log warning but continue - observations can still be pulled
                print(f"⚠️  Lookup builder warning (exit {lookup_result.returncode}): {lookup_result.stderr[:200]}")
            else:
                print("✅ Assignee email lookup table updated")
        
        # Step 2: Run extractor command
        result = subprocess.run(
            EXTRACTOR_CMD,
            shell=True,
            cwd=str(repo_root),
            capture_output=True,
            text=True,
            timeout=300  # 5 minute timeout
        )
        
        if result.returncode != 0:
            # Redact any potential secrets from stderr
            stderr = result.stderr[:400] if result.stderr else "Unknown error"
            # Simple redaction of common secret patterns
            for pattern in ['token', 'secret', 'password', 'key']:
                if pattern in stderr.lower():
                    stderr = stderr[:100] + "... [potentially sensitive output redacted]"
                    break
            
            raise HTTPException(
                status_code=500,
                detail={
                    "ok": False,
                    "stderr": stderr
                }
            )
        
        # Success
        refreshed_at = datetime.now().isoformat()
        return {
            "ok": True,
            "refreshedAt": refreshed_at
        }
        
    except subprocess.TimeoutExpired:
        raise HTTPException(
            status_code=500,
            detail={
                "ok": False,
                "stderr": "Extractor command timed out after 5 minutes"
            }
        )
    except Exception as e:
        raise HTTPException(
            status_code=500,
            detail={
                "ok": False,
                "stderr": str(e)[:400]
            }
        )

if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8082, reload=True)
