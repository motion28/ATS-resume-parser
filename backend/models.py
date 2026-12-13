from typing import Optional

from pydantic import BaseModel, ConfigDict, Field


class Experience(BaseModel):
    model_config = ConfigDict(extra="forbid")

    company: Optional[str] = None
    title: Optional[str] = None
    start_date: Optional[str] = None
    end_date: Optional[str] = None
    description: Optional[str] = None


class Project(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: Optional[str] = None
    technologies: list[str] = Field(default_factory=list)
    date: Optional[str] = None
    description: Optional[str] = None


class Education(BaseModel):
    model_config = ConfigDict(extra="forbid")

    institution: Optional[str] = None
    degree: Optional[str] = None
    field_of_study: Optional[str] = None
    graduation_date: Optional[str] = None


class ParsedResume(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: Optional[str] = None
    email: Optional[str] = None
    phone: Optional[str] = None
    location: Optional[str] = None
    skills: list[str] = Field(default_factory=list)
    experience: list[Experience] = Field(default_factory=list)
    projects: list[Project] = Field(default_factory=list)
    education: list[Education] = Field(default_factory=list)


class JobRequirements(BaseModel):
    model_config = ConfigDict(extra="forbid")

    requirements: list[str] = Field(default_factory=list)


class MatchRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    resume: ParsedResume
    job_description: str


class RequirementMatch(BaseModel):
    model_config = ConfigDict(extra="forbid")

    requirement: str
    score: float


class MatchResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    overall_score: int
    threshold: float
    matched: list[RequirementMatch] = Field(default_factory=list)
    missing: list[RequirementMatch] = Field(default_factory=list)
