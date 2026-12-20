from pydantic import BaseModel, Field
from typing import List, Optional

class ActionItem(BaseModel):
    task: str = Field(description="Description of the action item or task")
    owner: str = Field(default="Unassigned", description="Person or team responsible")
    due_date: str = Field(default="TBD", description="Due date or timeline")

class MeetingStructure(BaseModel):
    title: str = Field(default="Meeting Notes", description="Concise, professional title of the meeting")
    date: str = Field(default="", description="Date and time of meeting (or detected date)")
    attendees: List[str] = Field(default_factory=list, description="List of participants or attendees")
    summary: str = Field(default="", description="Executive overview or executive summary of the meeting")
    key_points: List[str] = Field(default_factory=list, description="Key discussion topics and highlights")
    decisions: List[str] = Field(default_factory=list, description="Explicit decisions reached or agreed upon")
    action_items: List[ActionItem] = Field(default_factory=list, description="List of actionable tasks with owners and due dates")
    open_questions: List[str] = Field(default_factory=list, description="Unresolved topics, risks, or open questions")
    next_steps: List[str] = Field(default_factory=list, description="Next steps and scheduling for upcoming milestones")

class OrganizeRequest(BaseModel):
    text: str
    meeting_type: str = "general"
    model_name: Optional[str] = None
    ollama_url: Optional[str] = "http://127.0.0.1:11434"

class PDFExportRequest(BaseModel):
    meeting_data: MeetingStructure
