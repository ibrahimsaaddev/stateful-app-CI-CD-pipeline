# Kubernetes Stateful Application & Database CI/CD

A hands-on DevOps project that deploys a containerized Flask application and PostgreSQL on Kubernetes, implements persistent storage and automated database backups, and automates schema migrations using Flyway and GitHub Actions.

> **Project focus:** Stateful workloads on Kubernetes, PostgreSQL persistence, database backup/restore, schema versioning, and automated database migration delivery.

## Table of Contents

- [Project Overview](#project-overview)
- [Architecture](#architecture)
- [Technology Stack](#technology-stack)
- [Kubernetes Infrastructure](#kubernetes-infrastructure)
- [Application API](#application-api)
- [PostgreSQL Persistence](#postgresql-persistence)
- [Automated Backups](#automated-backups)
- [Database Migrations with Flyway](#database-migrations-with-flyway)
- [Database CI/CD Pipeline](#database-cicd-pipeline)
- [Failure Testing and Idempotency](#failure-testing-and-idempotency)
- [Repository Structure](#repository-structure)
- [Running the Project](#running-the-project)
- [Screenshots](#screenshots)
- [Security Notes](#security-notes)
- [What I Learned](#what-i-learned)

## Project Overview

This project demonstrates how to run a database-backed application on Kubernetes while managing the database lifecycle through DevOps practices.

The application is a Flask-based Task Manager API. It runs as a Kubernetes Deployment and connects to a PostgreSQL database running as a StatefulSet. Kubernetes Services provide stable network access, while PersistentVolumeClaims preserve database files and backup files beyond individual Pod lifecycles.

The project also includes:

- PostgreSQL persistent storage using a PVC.
- Automated PostgreSQL backups using a Kubernetes CronJob.
- A separate lab database for safely practicing schema migrations.
- Version-controlled SQL migrations managed by Flyway.
- A GitHub Actions workflow that validates and applies database migrations.
- A self-hosted GitHub Actions runner on the same Ubuntu VM as the local Minikube cluster, allowing the workflow to reach the database through a local port-forward.

The migration lab uses a separate database named `task_manager_migrations_lab`. It is isolated from the application's primary `task_manager` database.

## Architecture

```mermaid
flowchart TB
    User[Client / curl] --> APIService[Kubernetes Service<br/>task-manager-api-service]
    APIService --> Flask[Flask API Pod<br/>Deployment]

    Flask --> DBService[PostgreSQL Service]
    DBService --> PG[PostgreSQL Pod<br/>StatefulSet: postgres-0]
    PG --> DataPVC[(postgres-pvc<br/>Persistent Volume)]

    PG --> BackupJob[Kubernetes CronJob<br/>postgres-backup]
    BackupJob --> BackupPVC[(postgres-backup-pvc<br/>Persistent Backups)]

    Dev[Developer] --> GitHub[GitHub Repository]
    GitHub --> Actions[GitHub Actions Workflow]
    Actions --> Runner[Self-hosted Runner<br/>Ubuntu VM]
    Runner --> Flyway[Flyway Docker Container]
    Flyway -->|JDBC via localhost:5433<br/>and kubectl port-forward| PG
    Flyway --> MigrationFiles[(Versioned SQL Files)]
```

### Main workflow

1. The Flask API runs inside Kubernetes and receives requests through a ClusterIP Service.
2. The API connects to PostgreSQL through the internal Kubernetes Service.
3. PostgreSQL stores its data on a PersistentVolumeClaim.
4. A scheduled Kubernetes CronJob creates database backups on a separate backup PVC.
5. SQL migration files are maintained in Git.
6. A push that changes files under `database/migrations/` triggers GitHub Actions.
7. The self-hosted runner checks out the repository and runs Flyway in Docker.
8. Flyway validates the migration history and applies pending migrations to the dedicated migration lab database.

## Technology Stack

| Area | Technologies |
|---|---|
| Application | Python, Flask, Gunicorn |
| Database | PostgreSQL 17 |
| Containers | Docker |
| Orchestration | Kubernetes, Minikube |
| Storage | PersistentVolumes, PersistentVolumeClaims |
| Backup | `pg_dump`, Kubernetes CronJob |
| Database migrations | Flyway Community Edition |
| CI/CD | GitHub Actions |
| Runner | Self-hosted GitHub Actions Runner on Ubuntu |
| Version control | Git, GitHub |

## Kubernetes Infrastructure

The application resources are deployed in the `task-manager` namespace.

### Backend

- Flask API packaged into a Docker image.
- Kubernetes Deployment manages the application Pod.
- ClusterIP Service exposes the API inside the cluster.
- Readiness/liveness checks help Kubernetes monitor application health.
- Application configuration and credentials are supplied through Kubernetes ConfigMap and Secret resources.

### PostgreSQL

- PostgreSQL runs as a one-replica StatefulSet.
- The Pod has a stable identity: `postgres-0`.
- A headless Service supports StatefulSet network identity.
- A ClusterIP Service provides a stable endpoint for application connections.
- A PersistentVolumeClaim is mounted at PostgreSQL's data directory.

### Storage

The project uses separate persistent storage claims for:

- PostgreSQL database files.
- PostgreSQL backup files.

This separates the database's active storage from the location where scheduled backup files are written.

## Application API

The Task Manager API includes the following endpoints:

| Method | Endpoint | Purpose |
|---|---|---|
| GET | `/live` | Checks whether the application process is alive. |
| GET | `/health` | Checks application health and database connectivity. |
| GET | `/tasks` | Lists tasks. |
| POST | `/tasks` | Creates a task. |
| GET | `/tasks/<id>` | Retrieves a task by ID. |
| PUT | `/tasks/<id>` | Updates a task. |
| DELETE | `/tasks/<id>` | Deletes a task. |

The `/health` endpoint checks the database connection and returns a healthy response only when the database is reachable.

Example:

```bash
curl http://localhost:5500/health
```

Expected response:

```json
{
  "database": "connected",
  "status": "healthy"
}
```

The exact response fields may also include application-specific information or error details.

## PostgreSQL Persistence

PostgreSQL is deployed as a StatefulSet rather than a standard Deployment because it is a stateful workload that needs stable identity and persistent storage.

The database files are stored on a PersistentVolumeClaim mounted into the PostgreSQL container. This means the database data is not intended to live only in the writable layer of a replaceable container.

The application connects to PostgreSQL through the Kubernetes Service, rather than depending on a Pod IP address.

## Automated Backups

A Kubernetes CronJob named `postgres-backup` runs a scheduled `pg_dump` backup.

- Schedule: daily at 02:00, according to the Kubernetes node's configured timezone.
- Backup destination: the mounted backup PVC.
- Backup naming: timestamped SQL dump files.
- Retention: the backup script keeps the latest seven backup files.

The backup workflow separates backup storage from the PostgreSQL data PVC.

A backup is only useful if it can be restored. During the project, a backup was restored into a separate test database to verify the restore process without overwriting the primary application database.

> The backup PVC is persistent storage within the same environment. It is not an off-site backup. Production environments should also consider storing encrypted copies in a separate failure domain.

## Database Migrations with Flyway

Flyway manages database **schema changes** through versioned SQL migration files.

The project contains the following migrations:

| Version | Migration | Schema change |
|---|---|---|
| V1 | `V1__create_tasks_table.sql` | Creates the `tasks_lab` table. |
| V2 | `V2__add_description_column.sql` | Adds the `description` column. |
| V3 | `V3__add_priority_column.sql` | Adds the `priority` column. |
| V4 | `V4__add_created_at_column.sql` | Adds the `created_at` column. |
| V5 | `V5__test_migration_failure.sql` | Adds the `status` column after the failure test was corrected. |

Flyway maintains a `flyway_schema_history` table that records applied migration versions, checksums, execution details, and success status.

### Important migration behavior tested

- Applied migrations are tracked in the schema history.
- Editing an already-applied migration changes its checksum and causes validation to fail.
- New schema changes should be introduced through new versioned migration files instead of modifying previously applied migrations.
- Flyway validation checks migration consistency and checksums; it does not guarantee that every SQL statement will execute successfully.
- PostgreSQL validates and executes the SQL when Flyway runs the migration.
- Running the migration pipeline again when the schema is already up to date does not reapply successful migrations.

The migration lab runs against `task_manager_migrations_lab`, keeping these exercises separate from the application's primary database.

## Database CI/CD Pipeline

The workflow is defined in:

```text
.github/workflows/database-migration.yml
```

### Trigger

The workflow runs when changes are pushed to `main` under:

```text
database/migrations/**
```

It can also be started manually using `workflow_dispatch`.

### Pipeline stages

1. **Checkout Repository** — checks out the commit that triggered the workflow.
2. **Check Docker** — verifies Docker is available on the self-hosted runner.
3. **Validate Migrations** — runs Flyway validation against the migration lab database.
4. **Apply Migrations** — runs Flyway migrate to apply pending schema changes.

### Why a self-hosted runner?

The PostgreSQL database is running inside a local Minikube cluster on the Ubuntu VM. GitHub-hosted runners cannot directly access a service bound to the developer's local machine.

A self-hosted runner on the same VM can reach the database through a local port-forward:

```bash
kubectl port-forward -n task-manager service/postgres-service 5433:5432
```

Flyway runs in a Docker container using host networking and connects to:

```text
jdbc:postgresql://127.0.0.1:5433/task_manager_migrations_lab
```

The runner initiates outbound communication with GitHub; the database does not need to be exposed publicly for this setup.

### Secrets and configuration

The workflow reads database credentials from GitHub Actions Secrets:

- `FLYWAY_USER`
- `FLYWAY_PASSWORD`

The database URL and Flyway migration location are configured as workflow environment variables. Credentials are not stored in the repository.

## Failure Testing and Idempotency

The pipeline was tested beyond a simple successful execution.

### 1. Invalid SQL migration

A test migration initially used a nonexistent PostgreSQL data type. Flyway validation passed because the migration's SQL syntax is checked by PostgreSQL during execution, not by Flyway's checksum validation.

The migration execution failed with a PostgreSQL error:

```text
ERROR: type "this_is_not_a_valid_type" does not exist
```

The migration was then corrected to add a valid `status` column and successfully applied.

### 2. No re-execution of applied migrations

The workflow was manually triggered again after all migrations had been applied.

Flyway reported that the schema was already at version 5 and no migration was necessary. This verified that successful migrations are not repeatedly applied.

### 3. Migration checksum validation

An already-applied migration was modified during the lab, which caused a checksum mismatch. The original file was restored, demonstrating why applied versioned migrations should be treated as immutable.

## Repository Structure

```text
.
├── .github/
│   └── workflows/
│       └── database-migration.yml
├── app/
│   ├── Dockerfile
│   ├── app.py
│   └── requirements.txt
├── database/
│   └── migrations/
│       ├── V1__create_tasks_table.sql
│       ├── V2__add_description_column.sql
│       ├── V3__add_priority_column.sql
│       ├── V4__add_created_at_column.sql
│       └── V5__test_migration_failure.sql
├── k8s/
│   ├── backend-deployment.yaml
│   ├── backend-service.yaml
│   ├── namespace.yaml
│   ├── postgres-backup-cronjob.yaml
│   ├── postgres-backup-pvc.yaml
│   ├── postgres-configmap.yaml
│   ├── postgres-headless-service.yaml
│   ├── postgres-pvc.yaml
│   ├── postgres-service.yaml
│   └── postgres-statefulset.yaml
└── .gitignore
```

## Running the Project

The following is a high-level guide for reproducing the project in a suitable Ubuntu environment with Docker, kubectl, and Minikube installed.

### 1. Start Minikube

```bash
minikube start
kubectl get nodes
```

### 2. Create the namespace and database credentials

```bash
kubectl apply -f k8s/namespace.yaml
```

Create the Kubernetes Secret locally. Replace the placeholders with your own credentials:

```bash
kubectl create secret generic postgres-secret \
  -n task-manager \
  --from-literal=POSTGRES_USER='<db-user>' \
  --from-literal=POSTGRES_PASSWORD='<db-password>' \
  --from-literal=DB_USER='<db-user>' \
  --from-literal=DB_PASSWORD='<db-password>'
```

Do not commit a Secret manifest containing real credentials.

### 3. Deploy PostgreSQL and storage

```bash
kubectl apply -f k8s/postgres-configmap.yaml
kubectl apply -f k8s/postgres-pvc.yaml
kubectl apply -f k8s/postgres-headless-service.yaml
kubectl apply -f k8s/postgres-service.yaml
kubectl apply -f k8s/postgres-statefulset.yaml
```

Check the database Pod and PVC:

```bash
kubectl get pods,pvc -n task-manager
```

### 4. Build and deploy the Flask API

Build the image using the Dockerfile:

```bash
docker build -t task-manager-api:<tag> ./app
```

If using Minikube's Docker environment, build the image in Minikube's Docker daemon or otherwise make the image available to the cluster. Ensure the image name and tag match the backend Deployment manifest.

Deploy the backend:

```bash
kubectl apply -f k8s/backend-deployment.yaml
kubectl apply -f k8s/backend-service.yaml
```

Check the resources:

```bash
kubectl get pods,svc -n task-manager
```

### 5. Configure database backups

```bash
kubectl apply -f k8s/postgres-backup-pvc.yaml
kubectl apply -f k8s/postgres-backup-cronjob.yaml
```

Check the CronJob:

```bash
kubectl get cronjob -n task-manager
```

### 6. Test the API

```bash
kubectl port-forward -n task-manager service/task-manager-api-service 5500:80
```

In another terminal:

```bash
curl http://localhost:5500/health
curl http://localhost:5500/tasks
```

### 7. Run Flyway locally against the migration lab

Create a dedicated lab database before running migrations. Do not point this practice workflow at a production database or the primary application database.

Keep the PostgreSQL port-forward running:

```bash
kubectl port-forward -n task-manager service/postgres-service 5433:5432
```

Run Flyway from the repository root:

```bash
docker run --rm --network host \
  -v "$PWD/database/migrations:/flyway/sql:ro" \
  flyway/flyway:13.13.0 \
  -url=jdbc:postgresql://127.0.0.1:5433/task_manager_migrations_lab \
  -user='<db-user>' \
  -password='<db-password>' \
  -locations=filesystem:/flyway/sql \
  migrate
```

For the CI/CD workflow, configure the self-hosted runner, keep the database port-forward available to it, and add the `FLYWAY_USER` and `FLYWAY_PASSWORD` repository secrets in GitHub.

> These commands describe the lab setup. Review resource names, image tags, database initialization, and credentials before applying them in another environment.

## Screenshots

Add the project screenshots under `docs/images/` using the filenames below.

| Screenshot | File |
|---|---|
| Kubernetes Pods and Services | `docs/images/01-kubernetes-resources.png` |
| PersistentVolumeClaims and Backup CronJob | `docs/images/02-persistent-storage-backups.png` |
| Application health and database connectivity | `docs/images/03-application-health.png` |
| Flyway migration history (V1–V5) | `docs/images/04-flyway-migration-history.png` |
| PostgreSQL `tasks_lab` table schema | `docs/images/05-database-schema.png` |
| Successful GitHub Actions migration pipeline | `docs/images/06-pipeline-success.png` |
| Failed migration test | `docs/images/07-pipeline-failure-test.png` |

Once the images are added to the repository, they can be embedded here:

### Kubernetes resources

![Kubernetes Pods and Services](docs/images/01-kubernetes-resources.png)

### Persistent storage and automated backups

![Persistent storage and backup resources](docs/images/02-persistent-storage-backups.png)

### Application health

![Application health check](docs/images/03-application-health.png)

### Flyway migration history

![Flyway migration history](docs/images/04-flyway-migration-history.png)

### Database schema

![PostgreSQL tasks_lab schema](docs/images/05-database-schema.png)

### Successful database CI/CD pipeline

![Successful GitHub Actions migration pipeline](docs/images/06-pipeline-success.png)

### Failed migration test

![Failed database migration test](docs/images/07-pipeline-failure-test.png)

## Security Notes

- Never commit `.env` files, passwords, tokens, Kubernetes Secret manifests containing real credentials, or database backups containing sensitive data.
- The self-hosted runner has access to its host environment. Only run trusted workflows and trusted repository code on it.
- Avoid exposing PostgreSQL publicly for this local lab.
- For production, use an appropriately secured secrets manager, least-privilege database credentials, runner isolation, and off-site encrypted backups.

## What I Learned

Through this project, I practiced:

- Deploying a database-backed application on Kubernetes.
- Understanding the difference between stateless Deployments and stateful workloads managed by StatefulSets.
- Using Services for stable in-cluster communication.
- Persisting database data with PersistentVolumes and PersistentVolumeClaims.
- Automating PostgreSQL backups with CronJobs and validating a restore into a separate database.
- Managing schema evolution with versioned Flyway migrations.
- Understanding migration checksums and why applied migrations should remain immutable.
- Building a GitHub Actions workflow for database validation and migration execution.
- Connecting GitHub Actions to a private local environment through a self-hosted runner.
- Testing successful migrations, invalid SQL failures, and repeated pipeline execution.

---

**Note:** This is a learning and portfolio project built in a local Minikube environment. It demonstrates core concepts and workflows; it is not presented as a production-ready deployment.
