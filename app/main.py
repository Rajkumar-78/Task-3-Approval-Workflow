import json, sqlite3, uuid
from datetime import datetime, timezone
from fastapi import FastAPI, HTTPException
from pydantic import BaseModel

DB = "approval.db"
app = FastAPI(title="Human Approval Workflow")

def db():
    con = sqlite3.connect(DB)
    con.row_factory = sqlite3.Row
    return con

def init_db():
    with db() as con:
        con.execute("""CREATE TABLE IF NOT EXISTS runs (
            id TEXT PRIMARY KEY, goal TEXT NOT NULL, state_json TEXT NOT NULL,
            status TEXT NOT NULL, created_at TEXT NOT NULL, updated_at TEXT NOT NULL)""")
        con.execute("""CREATE TABLE IF NOT EXISTS pending_actions (
            id TEXT PRIMARY KEY, run_id TEXT NOT NULL, action TEXT NOT NULL,
            payload_json TEXT NOT NULL, status TEXT NOT NULL, reviewer TEXT,
            reviewed_at TEXT, FOREIGN KEY(run_id) REFERENCES runs(id))""")
init_db()

class Goal(BaseModel):
    goal: str
class Review(BaseModel):
    reviewer: str

def now(): return datetime.now(timezone.utc).isoformat()

@app.post("/runs")
def create_run(request: Goal):
    if not request.goal.strip(): raise HTTPException(400, "Goal is required")
    run_id, action_id = str(uuid.uuid4()), str(uuid.uuid4())
    action = "draft_email" if "email" in request.goal.lower() else "update_crm"
    state = {"goal":request.goal,"steps":[{"action":action,"status":"awaiting_approval"}],
             "next_step":"resume_after_review","result":None}
    with db() as con:
        con.execute("INSERT INTO runs VALUES (?,?,?,?,?,?)",
                    (run_id,request.goal,json.dumps(state),"paused",now(),now()))
        con.execute("INSERT INTO pending_actions VALUES (?,?,?,?,?,?,?)",
                    (action_id,run_id,action,json.dumps({"preview":"Mock action awaiting reviewer"}),"pending",None,None))
    return {"run_id":run_id,"pending_action_id":action_id,"status":"paused","state":state}

def review_action(action_id, reviewer, decision):
    if not reviewer.strip(): raise HTTPException(400,"Reviewer is required")
    with db() as con:
        row = con.execute("SELECT * FROM pending_actions WHERE id=?",(action_id,)).fetchone()
        if not row: raise HTTPException(404,"Pending action not found")
        if row["status"] != "pending": raise HTTPException(409,"Action already reviewed")
        status = "approved" if decision == "approve" else "rejected"
        con.execute("UPDATE pending_actions SET status=?,reviewer=?,reviewed_at=? WHERE id=?",
                    (status,reviewer,now(),action_id))
        run = con.execute("SELECT * FROM runs WHERE id=?",(row["run_id"],)).fetchone()
        state = json.loads(run["state_json"])
        state["steps"].append({"action":row["action"],"status":status,"reviewer":reviewer})
        state["result"] = "Mock action completed after approval" if decision == "approve" else "Action rejected by reviewer; no change made."
        state["next_step"] = None
        run_status = "success" if decision == "approve" else "rejected"
        con.execute("UPDATE runs SET state_json=?,status=?,updated_at=? WHERE id=?",
                    (json.dumps(state),run_status,now(),row["run_id"]))
    return {"run_id":row["run_id"],"action_status":status,"run_status":run_status,"agent_report":state["result"]}

@app.post("/actions/{action_id}/approve")
def approve(action_id: str, request: Review):
    return review_action(action_id,request.reviewer,"approve")

@app.post("/actions/{action_id}/reject")
def reject(action_id: str, request: Review):
    return review_action(action_id,request.reviewer,"reject")

@app.get("/runs")
def list_runs():
    with db() as con:
        rows = con.execute("SELECT id,goal,status,created_at,updated_at FROM runs ORDER BY created_at DESC").fetchall()
    return [dict(r) for r in rows]

@app.get("/runs/{run_id}")
def get_run(run_id: str):
    with db() as con:
        row = con.execute("SELECT * FROM runs WHERE id=?",(run_id,)).fetchone()
        if not row: raise HTTPException(404,"Run not found")
        actions = con.execute("SELECT id,action,status,reviewer,reviewed_at FROM pending_actions WHERE run_id=?",(run_id,)).fetchall()
    result = dict(row); result["state"] = json.loads(result.pop("state_json")); result["actions"] = [dict(a) for a in actions]
    return result
