# RecruitmentOS

### AI-Powered Recruitment Automation & Voice Interview Platform

![Python](https://img.shields.io/badge/Python-3776AB?style=for-the-badge&logo=python&logoColor=white)
![FastAPI](https://img.shields.io/badge/FastAPI-009688?style=for-the-badge&logo=fastapi&logoColor=white)
![Next.js](https://img.shields.io/badge/Next.js-000000?style=for-the-badge&logo=nextdotjs&logoColor=white)
![TypeScript](https://img.shields.io/badge/TypeScript-3178C6?style=for-the-badge&logo=typescript&logoColor=white)
![MongoDB](https://img.shields.io/badge/MongoDB-47A248?style=for-the-badge&logo=mongodb&logoColor=white)
![PyTorch](https://img.shields.io/badge/PyTorch-EE4C2C?style=for-the-badge&logo=pytorch&logoColor=white)
![Whisper](https://img.shields.io/badge/OpenAI-Whisper-412991?style=for-the-badge)
![Status](https://img.shields.io/badge/Status-Functional_MVP-success?style=for-the-badge)

## Overview

RecruitmentOS is a full-stack recruitment automation platform designed to simplify hiring, reduce repetitive recruitment operations and streamline candidate communication.

It combines applicant tracking, automated screening, recruitment workflows, email automation and AI-assisted voice interviews within a unified platform.

## The Problem

Recruitment teams often struggle with:

- Manual candidate screening.
- Repetitive recruitment emails.
- Delayed candidate communication.
- Complex interview scheduling.
- Fragmented recruitment data.
- Limited visibility into hiring pipelines.

RecruitmentOS brings these operations together while maintaining human oversight of hiring decisions.

## Key Features

| Module | Capabilities |
|---|---|
| Dashboard | Recruitment metrics and pipeline analytics |
| Candidates | Candidate profiles, skills and qualifications |
| Jobs | Job openings and eligibility requirements |
| Screening | Configurable candidate eligibility screening |
| Applications | Applicant lifecycle management |
| Interviews | Scheduling, rescheduling and evaluation |
| Voice AI | Whisper-powered structured voice interviews |
| Workflows | Configurable recruitment automation |
| Email Templates | Recruitment communication templates |
| Campaigns | Email campaign preparation |
| Delivery Monitoring | Notification and delivery tracking |
| Hiring Decisions | Human-controlled selection and rejection |
| Authentication | JWT and role-based authorization |

## System Architecture

```mermaid
flowchart TD
    A[Recruiter Dashboard] --> C[Next.js Frontend]
    B[Candidate Interview Portal] --> C
    C --> D[FastAPI Backend]
    D --> E[(MongoDB)]
    D --> F[Screening Engine]
    D --> G[Recruitment Workflows]
    D --> H[Voice AI Service]
    G --> I[Email Infrastructure]
    H --> J[OpenAI Whisper]
    J --> K[PyTorch and FFmpeg]
    I --> L[Resend and Webhooks]
```

## Recruitment Workflow

```mermaid
flowchart TD
    A[Create Job] --> B[Register Candidates]
    B --> C[Create Applications]
    C --> D[Automated Screening]
    D --> E[Recruiter Review]
    E --> F[Shortlist Candidates]
    F --> G[Schedule Interview]
    G --> H[Structured Voice or Standard Interview]
    H --> I[Human Evaluation]
    I --> J[Final Hiring Decision]
    J --> K[Recruitment Notification Workflow]
```

## Voice AI Interview System

The voice interview module supports:

- Recruiter-defined interview questions.
- Secure token-based candidate invitations.
- Candidate consent management.
- Browser-based voice recording.
- Local Whisper speech-to-text processing.
- Editable transcript confirmation.
- Text-based answers as an alternative.
- Interview response reports.
- Invitation expiration and revocation.

The system assists interview operations without independently making hiring decisions based on candidate voices.

## Technology Stack

| Layer | Technologies |
|---|---|
| Frontend | Next.js, React, TypeScript |
| Styling | Tailwind CSS |
| Backend | Python, FastAPI |
| Database | MongoDB |
| Artificial Intelligence | OpenAI Whisper, PyTorch |
| Audio Processing | FFmpeg, Web Audio API |
| Authentication | JWT, Argon2 |
| Email Infrastructure | Resend, Webhooks, Sandbox Provider |
| Data Visualization | Recharts |
| Testing | Pytest, HTTPX, ESLint, TypeScript |

## Repository Structure

```text
RecruitmentOS/
├── backend/
│   ├── app/
│   │   ├── core/
│   │   ├── routers/
│   │   ├── schemas/
│   │   └── services/
│   ├── tests/
│   └── requirements.txt
├── frontend/
│   ├── src/
│   ├── public/
│   └── package.json
├── voice-service/
│   ├── recruitment_voice.py
│   └── requirements.txt
├── .gitignore
└── README.md
```

## Security and Privacy

- JWT-based authentication.
- Role-based authorization.
- Organization-scoped recruitment records.
- Hashed candidate invitation tokens.
- Candidate consent and transcript confirmation.
- Input validation and audit logging.
- Controlled email delivery configuration.
- Environment-based credential management.

## Testing and Validation

RecruitmentOS has undergone extensive local development testing across:

- Backend API and service regression suites.
- Recruitment lifecycle operations.
- Concurrent operations and data integrity.
- Email delivery safety.
- Voice transcription.
- Candidate invitation security and revocation.
- Frontend TypeScript and ESLint validation.

Selected core tests are included in this repository. Environment-specific regression suites are maintained separately.

## Local Development Requirements

- Python
- Node.js and npm
- MongoDB
- FFmpeg
- Whisper model dependencies

The frontend, backend and voice service operate as separate local services.

Private environment configuration is required. Detailed installation and deployment instructions are planned for a subsequent release.

## Target Users

- Human Resources teams.
- Recruitment agencies.
- Staffing companies.
- Corporate hiring departments.
- College placement departments.

## Project Status

**Functional MVP**

Core recruitment workflows and structured voice interviews have been implemented and tested locally.

Production deployment, additional security hardening and scalability testing remain under development. Voice interview functionality is currently restricted to an isolated test environment.

## Future Roadmap

- [ ] Production deployment
- [ ] Advanced recruitment analytics
- [ ] Scalable Voice AI processing
- [ ] Additional recruitment integrations
- [ ] Enhanced reporting
- [ ] Expanded workflow customization

## Developer

### C Ajay Sainath

AI/ML Developer | Full-Stack Development | AI Automation

[GitHub Profile](https://github.com/ajaysainath)

Open to professional opportunities, technical collaborations and discussions with potential clients.

---

RecruitmentOS explores how artificial intelligence and automation can improve recruitment operations while maintaining human oversight.
