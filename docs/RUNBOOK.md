# Operations Runbook — ResearchLens-AI

## 1. Local Docker Compose Deployment

### Start Full Stack
```bash
docker compose up --build -d
docker compose ps
```
Wait until `backend`, `frontend`, and `nginx` report `healthy`.

### Windows PowerShell Equivalent
```powershell
.\scripts\deploy.ps1 -Action up
.\scripts\deploy.ps1 -Action status
```

### Enable Full Neural Embeddings (`sentence-transformers`)
```bash
INSTALL_ML=true EMBED_BACKEND=sentence-transformers docker compose up --build -d
```

### Enable Optional Gemini LLM Mode
Create `.env` at repository root (gitignored):
```dotenv
GEMINI_API_KEY=your_api_key_here
GEMINI_MODEL=gemini-1.5-flash
```
Then restart the backend:
```bash
docker compose up -d backend
```

### Development Mode (Hot Reload)
```bash
docker compose -f docker-compose.yml -f docker-compose.dev.yml up --build
```

## 2. Health Verification & Smoke Testing
```bash
curl -sf http://127.0.0.1:8000/health
curl -sf http://127.0.0.1:8000/health/ready
curl -sf http://127.0.0.1:8501/_stcore/health
curl -sf http://127.0.0.1/nginx-health
curl -sf http://127.0.0.1/api/health
curl -sf http://127.0.0.1:9090/-/ready
python scripts/smoke_test.py --base-url http://127.0.0.1:8000
```

## 3. Kubernetes Deployment (kind / Minikube)

```bash
# Build images locally
docker build --target backend -t researchlens-backend:1.1.0 ./research_lens
docker build --target frontend -t researchlens-frontend:1.1.0 ./research_lens

# Load into kind (for Minikube use: minikube image load ...)
kind load docker-image researchlens-backend:1.1.0 researchlens-frontend:1.1.0

# Optional secret for Gemini API key
cp k8s/secret.example.yaml k8s/secret.yaml
kubectl apply -f k8s/secret.yaml

# Deploy via Kustomize (update image names in k8s/*.yaml if using local tags)
kubectl apply -k k8s
kubectl -n research-lens rollout status deployment/researchlens-backend
kubectl -n research-lens rollout status deployment/researchlens-frontend

# Local port-forward if Ingress is not installed
kubectl -n research-lens port-forward svc/researchlens-frontend 8501:8501
kubectl -n research-lens port-forward svc/researchlens-backend 8000:8000
```

## 4. Rollback Procedures

### Docker Compose Rollback
```bash
./scripts/deploy.sh rollback <previous-version-tag>
```

### Kubernetes Rollback
```bash
kubectl -n research-lens rollout history deployment/researchlens-backend
kubectl -n research-lens rollout undo deployment/researchlens-backend
kubectl -n research-lens rollout undo deployment/researchlens-frontend
```

## 5. Common Troubleshooting

| Symptom | Likely Cause | Resolution |
|---|---|---|
| Streamlit stuck on "Connecting..." behind Nginx | Missing WebSocket upgrade headers | Verify `/_stcore/stream` block in `nginx/nginx.conf` |
| Backend readiness returns `503` | `/app/data` or `/app/reports` not writable by UID `10001` | Verify volume ownership (`chown -R 10001:10001`) or K8s `fsGroup: 10001` |
| `/analyze` returns `422` | Scanned image PDF, non-PDF file, or spoofed header | Ensure text-selectable PDFs starting with `%PDF-` and `< 25 MB` |
| Port 80 already in use | Host service bound to port 80 | Start with `NGINX_PORT=8080 docker compose up -d` |
| Prometheus target `DOWN` | Backend unhealthy or network mismatch | Check `docker compose logs backend` and verify `backend:8000/metrics` |
| K8s PVC stuck or Multi-Attach error | Backend scaled > 1 replica with SQLite RWO PVC | Keep `researchlens-backend` at `replicas: 1` with `strategy: Recreate` |
| Docker build takes too long | `INSTALL_ML=true` pulling PyTorch | Leave default `INSTALL_ML=false` for fast offline hash-embedding builds |

## 6. GitHub Actions → Docker Hub → AWS EC2 Deployment
Configure repository secrets in **Settings → Secrets and variables → Actions**:
- **Docker Hub:** `DOCKERHUB_USERNAME`, `DOCKERHUB_TOKEN`
- **AWS EC2:** `EC2_HOST`, `EC2_USER` (e.g., `ubuntu`), `EC2_SSH_KEY` (private `.pem`), optional `EC2_APP_DIR` (`/opt/researchlens/app`), `EC2_SSH_PORT` (`22`), `EC2_KNOWN_HOSTS`

On the EC2 host (bootstrapped via `terraform/` or manually with Docker Compose v2), clone this repository into `/opt/researchlens/app`. Subsequent pushes to `main` automatically publish `sha-<commit>` + `latest` tags to Docker Hub, run the Compose smoke test, SSH into EC2, pull the exact `sha-<commit>` images, restart containers with `--no-build`, and probe `http://127.0.0.1:8000/health/ready`.

## 7. Cleanup
```bash
docker compose down            # preserves stored reports & Grafana data
docker compose down -v         # deletes named volumes (destructive)
```
