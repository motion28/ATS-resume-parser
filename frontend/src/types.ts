export type Experience = {
  company: string | null
  title: string | null
  start_date: string | null
  end_date: string | null
  description: string | null
}

export type Project = {
  name: string | null
  technologies: string[]
  date: string | null
  description: string | null
}

export type Education = {
  institution: string | null
  degree: string | null
  field_of_study: string | null
  graduation_date: string | null
}

export type ParsedResume = {
  name: string | null
  email: string | null
  phone: string | null
  location: string | null
  skills: string[]
  experience: Experience[]
  projects: Project[]
  education: Education[]
}

export type ParseResult = {
  filename: string
  text: string
  resume: ParsedResume
}

export type RequirementMatch = {
  requirement: string
  score: number
}

export type MatchResult = {
  overall_score: number
  threshold: number
  matched: RequirementMatch[]
  missing: RequirementMatch[]
}

function hasNullableStrings(value: unknown, fields: string[]): value is Record<string, unknown> {
  return typeof value === 'object' && value !== null && fields.every((field) => {
    const item = (value as Record<string, unknown>)[field]
    return item === null || typeof item === 'string'
  })
}

function isRequirementMatch(value: unknown): value is RequirementMatch {
  if (typeof value !== 'object' || value === null) return false
  const item = value as Record<string, unknown>
  return typeof item.requirement === 'string'
    && typeof item.score === 'number'
    && Number.isFinite(item.score)
}

// TypeScript types alone do not validate JSON received over HTTP.
export function isParseResult(value: unknown): value is ParseResult {
  if (typeof value !== 'object' || value === null) return false
  const data = value as Record<string, unknown>
  const resume = data.resume
  return typeof data.filename === 'string' && typeof data.text === 'string'
    && hasNullableStrings(resume, ['name', 'email', 'phone', 'location'])
    && Array.isArray(resume.skills) && resume.skills.every((skill) => typeof skill === 'string')
    && Array.isArray(resume.experience) && resume.experience.every((item) =>
      hasNullableStrings(item, ['company', 'title', 'start_date', 'end_date', 'description']))
    && Array.isArray(resume.projects) && resume.projects.every((item) =>
      hasNullableStrings(item, ['name', 'date', 'description'])
      && Array.isArray((item as Record<string, unknown>).technologies)
      && ((item as Record<string, unknown>).technologies as unknown[]).every((tech) => typeof tech === 'string'))
    && Array.isArray(resume.education) && resume.education.every((item) =>
      hasNullableStrings(item, ['institution', 'degree', 'field_of_study', 'graduation_date']))
}

export function isMatchResult(value: unknown): value is MatchResult {
  if (typeof value !== 'object' || value === null) return false
  const data = value as Record<string, unknown>
  return typeof data.overall_score === 'number'
    && Number.isFinite(data.overall_score)
    && data.overall_score >= 0
    && data.overall_score <= 100
    && typeof data.threshold === 'number'
    && Number.isFinite(data.threshold)
    && Array.isArray(data.matched) && data.matched.every(isRequirementMatch)
    && Array.isArray(data.missing) && data.missing.every(isRequirementMatch)
}
