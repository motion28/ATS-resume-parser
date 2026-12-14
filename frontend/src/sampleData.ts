import type { ParseResult } from './types'

export const SAMPLE_PARSE_RESULT: ParseResult = {
  filename: 'sample-resume-jordan-rivera.pdf',
  text: `Jordan Rivera
jordan.rivera@example.com | (555) 014-8821 | Austin, TX

Technical Skills
Languages: Python, TypeScript, JavaScript, SQL
Frameworks & APIs: React, Node.js, FastAPI, REST APIs
Tools & Databases: Docker, Git, PostgreSQL, Linux, CI/CD

Experience
Software Engineer | Northstar Logistics — Austin, TX | Jun 2023 – Present
• Built reusable React and TypeScript interfaces for an internal shipment tracking web application.
• Developed Python and FastAPI REST APIs backed by PostgreSQL to process customer order updates.
• Standardized builds and deployments using Docker containers and automated CI/CD pipelines.
• Investigated production issues using structured application logs and resolved backend defects with QA.

Projects
Fleet Status Portal | React, TypeScript, FastAPI, Docker | 2025
• Built a full-stack status dashboard that ingests webhook events and displays real-time delivery alerts.

Education
State University — B.S. in Computer Science, May 2023`,
  resume: {
    name: 'Jordan Rivera',
    email: 'jordan.rivera@example.com',
    phone: '(555) 014-8821',
    location: 'Austin, TX',
    skills: [
      'Python',
      'TypeScript',
      'JavaScript',
      'SQL',
      'React',
      'Node.js',
      'FastAPI',
      'REST APIs',
      'Docker',
      'Git',
      'PostgreSQL',
      'Linux',
      'CI/CD',
    ],
    experience: [
      {
        company: 'Northstar Logistics',
        title: 'Software Engineer',
        start_date: 'Jun 2023',
        end_date: 'Present',
        description:
          '• Built reusable React and TypeScript interfaces for an internal shipment tracking web application.\n' +
          '• Developed Python and FastAPI REST APIs backed by PostgreSQL to process customer order updates.\n' +
          '• Standardized builds and deployments using Docker containers and automated CI/CD pipelines.\n' +
          '• Investigated production issues using structured application logs and resolved backend defects with QA.',
      },
    ],
    projects: [
      {
        name: 'Fleet Status Portal',
        technologies: ['React', 'TypeScript', 'FastAPI', 'Docker'],
        date: '2025',
        description:
          'Built a full-stack status dashboard that ingests webhook events and displays real-time delivery alerts.',
      },
    ],
    education: [
      {
        institution: 'State University',
        degree: 'B.S.',
        field_of_study: 'Computer Science',
        graduation_date: 'May 2023',
      },
    ],
  },
}

export const SAMPLE_JOB_DESCRIPTION = `Software Engineer — Full Stack

Requirements:
- Experience developing backend services and REST APIs in Python
- Frontend development experience using React and TypeScript
- Proficiency working with SQL and relational databases such as PostgreSQL
- Experience containerizing applications with Docker
- Hands-on experience deploying and managing workloads on Kubernetes
- Experience designing and maintaining GraphQL APIs`
