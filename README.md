\# RecruitmentOS



\### AI-Powered Recruitment Automation \& Voice Interview Platform



RecruitmentOS is a full-stack recruitment management platform designed to simplify hiring, automate repetitive recruitment operations and streamline candidate communication.



It brings candidate management, automated screening, recruitment workflows, email automation and AI-assisted voice interviews into a unified platform.



\## Key Features



\- \*\*Recruitment Dashboard:\*\* Centralized hiring metrics, pipeline tracking and recruitment analytics.

\- \*\*Candidate Management:\*\* Manage candidate profiles, qualifications, experience and technical skills.

\- \*\*Job Management:\*\* Create job openings and configure eligibility requirements.

\- \*\*Automated Screening:\*\* Evaluate candidates against configurable recruitment criteria.

\- \*\*Application Tracking:\*\* Manage applications throughout the recruitment lifecycle.

\- \*\*Interview Management:\*\* Schedule, reschedule, cancel and evaluate interviews.

\- \*\*Voice AI Interviews:\*\* Conduct structured interviews using Whisper-powered speech recognition.

\- \*\*Candidate Interview Portal:\*\* Token-based invitations, consent management, voice recording and transcript confirmation.

\- \*\*Email Automation:\*\* Configurable templates, recruitment workflows, campaign drafts and delivery monitoring.

\- \*\*Human-Controlled Hiring:\*\* Recruiters retain responsibility for evaluation and final hiring decisions.

\- \*\*Role-Based Access:\*\* Organization-level data isolation and permission management.



\## Technology Stack



| Component | Technologies |

|---|---|

| Frontend | Next.js, React, TypeScript, Tailwind CSS |

| Backend | Python, FastAPI |

| Database | MongoDB |

| Artificial Intelligence | OpenAI Whisper, PyTorch |

| Audio Processing | FFmpeg, Web Audio API |

| Authentication | JWT, Argon2 |

| Email Infrastructure | Resend, Webhooks, Sandbox Provider |

| Analytics | Recharts |

| Testing | Pytest, HTTPX, ESLint, TypeScript |



\## System Architecture



```text

Recruiter Dashboard / Candidate Portal

&#x20;                |

&#x20;         Next.js Frontend

&#x20;                |

&#x20;           FastAPI API

&#x20;                |

&#x20;    +-----------+-----------+

&#x20;    |           |           |

&#x20; MongoDB    Recruitment   Voice AI

&#x20; Database    Workflows     Service

&#x20;                |           |

&#x20;             Email       Whisper

&#x20;          Infrastructure  PyTorch

```



\## Recruitment Workflow



1\. Create a job opening.

2\. Register candidates and applications.

3\. Configure and execute screening rules.

4\. Review screening results and shortlist candidates.

5\. Schedule interviews.

6\. Conduct structured voice-assisted interviews where enabled.

7\. Review confirmed candidate responses.

8\. Record human-controlled hiring decisions.

9\. Prepare recruitment notifications through configured workflows.



\## Voice AI Interview System



The voice interview module supports:



\- Recruiter-defined interview questions.

\- Token-based candidate invitations.

\- Candidate consent before participation.

\- Browser-based voice recording.

\- Local Whisper speech-to-text processing.

\- Editable transcript confirmation.

\- Text-based answers as an alternative to voice.

\- Interview response reports for recruiter review.

\- Invitation revocation and expiration.



The system does not independently make hiring decisions based on candidate voices.



\## Repository Structure



```text

RecruitmentOS/

├── backend/

│   ├── app/

│   ├── tests/

│   └── requirements.txt

├── frontend/

│   ├── src/

│   ├── public/

│   └── package.json

├── voice-service/

│   ├── recruitment\_voice.py

│   └── requirements.txt

├── .gitignore

└── README.md

```



\## Security and Privacy



\- JWT-based authentication.

\- Role-based authorization.

\- Organization-scoped recruitment records.

\- Hashed candidate invitation tokens.

\- Candidate consent and transcript confirmation.

\- Input validation and audit logging.

\- Controlled email delivery configuration.

\- Environment-based credential management.



\## Testing and Validation



The project has undergone extensive local development testing, including:



\- Backend API and service regression testing.

\- Recruitment lifecycle validation.

\- Concurrent operation and data integrity testing.

\- Email delivery safety testing.

\- Voice transcription testing.

\- Candidate invitation and revocation testing.

\- Frontend TypeScript and ESLint validation.



Selected core tests are included in this repository. Environment-specific regression suites are maintained separately.



\## Local Development Requirements



\- Python

\- Node.js and npm

\- MongoDB

\- FFmpeg

\- Whisper model dependencies



The backend, frontend and voice service run as separate local services. Private environment configuration is required.



Detailed installation and deployment instructions are planned for a subsequent release.



\## Project Status



\*\*Functional MVP\*\*



Core recruitment workflows and structured voice interviews have been implemented and tested locally.



Production deployment, additional security hardening, scalability testing and production Voice AI availability remain under development. Voice interview functionality is currently restricted to an isolated test environment.



\## Future Improvements



\- Production deployment.

\- Advanced recruitment analytics.

\- Scalable Voice AI processing.

\- Additional recruitment integrations.

\- Enhanced reporting and workflow customization.



\## Target Users



\- Human Resources teams

\- Recruitment agencies

\- Staffing companies

\- Corporate hiring departments

\- College placement departments



\## Developer



\*\*C Ajay Sainath\*\*



AI/ML Developer | Full-Stack Development | AI Automation



RecruitmentOS was developed to explore how artificial intelligence and automation can improve recruitment operations while maintaining human oversight.

