<div align="center">

# Cloud Vault

# https://cloudvault-frontend-ten.vercel.app


**A secure, self-hostable file storage platform built on FastAPI, PostgreSQL, and S3-compatible object storage.**

</div>

---

## Table of Contents

- [Overview](#overview)
- [Key Features](#key-features)
- [Architecture](#architecture)
- [Upload Workflow](#upload-workflow)
- [Data and Storage Design](#data-and-storage-design)
- [Security](#security)
- [Technology Stack](#technology-stack)
- [Getting Started](#getting-started)
- [Configuration](#configuration)
- [Deployment](#deployment)
- [Project Structure](#project-structure)
- [Engineering Concepts](#engineering-concepts)
- [Roadmap](#roadmap)
- [Project Status](#project-status)

---

## Overview

Cloud Vault is a cloud-based file management application that lets users securely upload, store, manage, and retrieve their files. It cleanly separates **file metadata** from **file contents**: PostgreSQL holds structured application data, while a private Backblaze B2 bucket holds the objects themselves.

Files are uploaded directly from the client to object storage using time-limited presigned URLs, so the API server never proxies file bytes. The project serves as a practical implementation of production-oriented backend practices, including authentication, REST API design, relational data modeling, object storage integration, and secure file handling.

## Key Features

| Capability | Description |
|---|---|
| **User authentication** | Account registration and login with JWT-based access control. |
| **Direct-to-storage uploads** | Files are uploaded straight to object storage via presigned URLs. |
| **Private object storage** | File contents are kept in a private Backblaze B2 bucket. |
| **Metadata management** | File information and upload states are tracked in PostgreSQL. |
| **File management** | Users manage their files through a lightweight web interface. |
| **REST API** | Backend services implemented with FastAPI, with interactive OpenAPI documentation. |
| **Schema migrations** | Versioned database changes managed with Alembic. |

> The feature set continues to evolve as the project develops.

## Architecture

Cloud Vault follows a client-server architecture with independent database and object storage layers.

```mermaid
flowchart TD
    A[User / Browser] --> B[Frontend - Vercel]
    B -->|HTTP / REST API| C[FastAPI Backend - Render]
    C --> D[(Supabase PostgreSQL)]
    C -->|Generate presigned URL| B
    B -->|Direct file upload| E[Backblaze B2]
    E -->|Upload result| B
    B -->|Upload confirmation| C
    C --> D
```

### Components

| Component | Technology | Responsibility |
|---|---|---|
| Frontend | HTML, CSS, JavaScript | User interface and API communication |
| Backend | FastAPI | Business logic, authentication, and file operations |
| Database | Supabase PostgreSQL | User accounts and file metadata |
| Object storage | Backblaze B2 | File contents |
| Storage client | Boto3 | S3-compatible storage integration |
| ORM | SQLAlchemy | Database access layer |
| Migrations | Alembic | Schema version control |
| Frontend hosting | Vercel | Static frontend deployment |
| Backend hosting | Render | API deployment |

## Upload Workflow

Cloud Vault uses a direct-to-object-storage upload pattern. File contents travel from the browser to Backblaze B2 without passing through the backend.

1. **Initialize upload.** The frontend sends file metadata to the FastAPI backend.
2. **Create metadata record.** The backend validates the request and creates a database record with an initial (pending) upload status.
3. **Generate presigned URL.** The backend issues a time-limited presigned URL using Boto3.
4. **Upload directly.** The frontend uploads the file to Backblaze B2 using the presigned URL.
5. **Confirm upload.** On success, the frontend calls the backend confirmation endpoint.
6. **Verify and finalize.** The backend verifies the object exists in storage and updates the database record.

```mermaid
sequenceDiagram
    participant U as User
    participant F as Frontend
    participant B as FastAPI
    participant DB as PostgreSQL
    participant S as Backblaze B2

    U->>F: Select file
    F->>B: Initialize upload
    B->>DB: Create pending record
    B->>S: Generate presigned URL
    B-->>F: Return upload URL
    F->>S: PUT file directly
    S-->>F: Upload success
    F->>B: Confirm upload
    B->>S: Verify object
    B->>DB: Update file status
    B-->>F: Confirmation response
    F-->>U: Show uploaded file
```

### Why presigned URLs?

Presigned URLs grant temporary, scoped access to private objects without exposing storage credentials to the browser.

- The backend does not proxy file contents.
- Large uploads do not consume backend bandwidth.
- Storage credentials remain server-side.
- Upload access is time-limited.

## Data and Storage Design

Structured metadata and binary content are stored separately, keeping the application database lightweight while object storage handles file data at scale.

| Layer | Stores |
|---|---|
| **PostgreSQL** | User information, file identifiers, file names, file sizes, MIME types, object keys, upload statuses, and additional file metadata |
| **Backblaze B2** | Uploaded file contents, stored as objects in a private bucket |

## Security

- **Credential handling:** Passwords are stored only as secure hashes, never in plaintext.
- **Access control:** Protected endpoints require authentication, and all file operations enforce user ownership.
- **Private storage:** Object storage buckets remain private; access is granted only through short-lived presigned URLs.
- **Secrets management:** Storage and database credentials are supplied through environment variables.
- **Input validation:** Upload requests are validated before records or presigned URLs are created.
- **Cross-origin policy:** Browser-to-storage communication is governed by explicit CORS rules on the bucket.

> **Important:** Never commit `.env` files, database passwords, application keys, or other secrets to version control.

## Technology Stack

| Area | Technologies |
|---|---|
| **Backend** | Python, FastAPI, SQLAlchemy, Pydantic, Boto3, Alembic |
| **Database and storage** | PostgreSQL, Supabase, Backblaze B2 (S3-compatible API) |
| **Frontend** | HTML, CSS, JavaScript |
| **Deployment** | Vercel, Render |

## Getting Started

### Prerequisites

- Python 3.11 or later
- Git
- PostgreSQL, or a Supabase PostgreSQL project
- A Backblaze B2 account with a private bucket

### 1. Clone the repository

```bash
git clone <YOUR_REPOSITORY_URL>
cd cloud-vault
```

### 2. Set up the backend

```bash
cd backend
python -m venv venv

# macOS / Linux
source venv/bin/activate

# Windows (PowerShell)
# venv\Scripts\Activate.ps1

pip install -r requirements.txt
```

### 3. Configure environment variables

Create a `.env` file in the `backend` directory (see [Configuration](#configuration) for all variables):

```env
DATABASE_URL=your_postgresql_connection_string

SECRET_KEY=your_application_secret
ALGORITHM=HS256
ACCESS_TOKEN_EXPIRE_MINUTES=30
REFRESH_TOKEN_EXPIRE_DAYS=7

AWS_ACCESS_KEY_ID=your_b2_application_key_id
AWS_SECRET_ACCESS_KEY=your_b2_application_key
AWS_REGION=ca-east-006
S3_BUCKET_NAME=cloud-vault-files
S3_ENDPOINT_URL=https://s3.ca-east-006.backblazeb2.com
```

### 4. Apply database migrations

```bash
alembic upgrade head
```

### 5. Start the backend

```bash
uvicorn app.main:app --reload
```

| Resource | URL |
|---|---|
| API | `http://127.0.0.1:8000` |
| Interactive API docs (Swagger UI) | `http://127.0.0.1:8000/docs` |

### 6. Run the frontend

Serve the `frontend` directory with any local development server and set the API base URL to your running backend address.

## Configuration

| Variable | Description |
|---|---|
| `DATABASE_URL` | PostgreSQL connection string |
| `SECRET_KEY` | Secret used to sign authentication tokens |
| `ALGORITHM` | Token signing algorithm (e.g., `HS256`) |
| `ACCESS_TOKEN_EXPIRE_MINUTES` | Access token lifetime, in minutes |
| `REFRESH_TOKEN_EXPIRE_DAYS` | Refresh token lifetime, in days |
| `AWS_ACCESS_KEY_ID` | Backblaze B2 application key ID |
| `AWS_SECRET_ACCESS_KEY` | Backblaze B2 application key |
| `AWS_REGION` | Bucket region (e.g., `ca-east-006`) |
| `S3_BUCKET_NAME` | Name of the private storage bucket |
| `S3_ENDPOINT_URL` | S3-compatible endpoint for the bucket's region |

Values shown in this document are illustrative placeholders. Use the variable names defined in your application's configuration module.

## Deployment

| Service | Platform |
|---|---|
| Frontend | Vercel |
| Backend | Render |
| Database | Supabase |
| Object storage | Backblaze B2 |

The deployed frontend communicates with the FastAPI backend, which in turn interacts with PostgreSQL and Backblaze B2.

## Project Structure

```text
cloud-vault/
├── backend/
│   ├── app/
│   │   ├── main.py          # Application entry point
│   │   ├── config.py        # Environment-based configuration
│   │   ├── s3_client.py     # Object storage client
│   │   └── ...
│   ├── alembic/             # Database migrations
│   ├── requirements.txt
│   └── .env                 # Local only; never committed
├── frontend/
│   ├── index.html
│   ├── app.js
│   └── ...
└── README.md
```

> The structure shown is representative and may differ slightly from the current repository layout.

## Engineering Concepts

Cloud Vault is also a practical study in backend and systems design:

- Client-server architecture
- RESTful API design
- Authentication and authorization with JWT
- Relational database design and SQLAlchemy ORM
- Database migrations
- S3-compatible object storage
- Presigned URLs and direct-to-storage uploads
- CORS configuration
- Environment-based configuration
- Cloud deployment and infrastructure
- Upload state management and failure handling

## Roadmap

- [ ] Stronger upload validation and failure recovery
- [ ] Comprehensive file and folder management
- [ ] Pagination and query optimization
- [ ] Structured logging and monitoring
- [ ] Rate limiting and abuse prevention
- [ ] Automated test suite
- [ ] Improved handling of large files

## Project Status

Cloud Vault is under active development. The core architecture and cloud deployment are in place, and current work focuses on hardening and improving the existing implementation.

---

<div align="center">

Built as a hands-on backend engineering and system design project.

</div>
