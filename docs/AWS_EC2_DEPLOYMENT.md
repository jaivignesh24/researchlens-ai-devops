# Beginner-Friendly AWS EC2 Deployment Guide — ResearchLens-AI

This guide walks you step by step through deploying **ResearchLens-AI** (Streamlit frontend, FastAPI backend, Nginx reverse proxy, Prometheus, and Grafana) on an **AWS EC2 Ubuntu Linux** instance so the Streamlit app is publicly accessible at `http://<EC2_PUBLIC_IP>` while keeping your API keys secret.

> **Architecture note:** Only **port 80** (Nginx) needs to be open to the public internet. Nginx routes `/` (and Streamlit WebSockets) to the frontend (`:8501`) and `/api/` to the backend (`:8000`). Ports `8000`, `8501`, and `9090` stay closed in the Security Group for better security.

---

## Step 1 — Create an EC2 Linux Instance (AWS Console)

1. Sign in to the [AWS Management Console](https://console.aws.amazon.com/ec2/).
2. Pick a region near you (for example, **Asia Pacific (Mumbai) `ap-south-1`**).
3. Click **Launch instance** and configure:
   - **Name:** `researchlens-ai`
   - **AMI:** **Ubuntu Server 24.04 LTS (HVM), SSD Volume Type** (`64-bit x86`)
   - **Instance type:** `t3.small` (2 vCPU, 2 GB RAM — recommended minimum for the full 7-container stack including monitoring) or `t3.medium` (4 GB RAM — smoother if enabling `sentence-transformers` later)
     - *Note:* `t2.micro`/`t3.micro` (1 GB RAM) may run out of memory with 7 containers running simultaneously.
   - **Key pair:** Click **Create new key pair** → name it `researchlens-key` → type **RSA** → format **`.pem`** → download and save it safely (e.g., `C:\Users\<you>\Downloads\researchlens-key.pem`). **Never commit this file to Git.**
   - **Storage:** Change root volume from 8 GB to **25–30 GiB (`gp3`)**.
4. Under **Network settings → Firewall (security groups)**, create a new security group named `researchlens-sg` with these **Inbound rules**:

| Type | Protocol | Port | Source | Purpose |
|---|---|---|---|---|
| SSH | TCP | `22` | **My IP** | Secure terminal access only from your computer |
| HTTP | TCP | `80` | `0.0.0.0/0` | Public access to Streamlit UI (`/`) and API (`/api/`) via Nginx |
| HTTPS | TCP | `443` | `0.0.0.0/0` | Optional (if you add a domain + TLS later) |
| Custom TCP | TCP | `3000` | **My IP** | Optional private access to Grafana dashboard |

> Leave ports `8000`, `8501`, and `9090` **closed**—internal containers communicate over Docker bridge networks (`edge_net`, `monitoring_net`) and Nginx exposes only what users need.

5. Click **Launch instance**.
6. Open **Instances**, select `researchlens-ai`, and copy its **Public IPv4 address** (referred to below as `<EC2_PUBLIC_IP>`).

---

## Step 2 — Connect to Your EC2 Instance from Windows PowerShell

Run in PowerShell:
```powershell
# Restrict key permissions (Windows SSH rejects overly open .pem files)
icacls "$env:USERPROFILE\Downloads\researchlens-key.pem" /inheritance:r /grant:r "$($env:USERNAME):(R)"

# Connect via SSH
ssh -i "$env:USERPROFILE\Downloads\researchlens-key.pem" ubuntu@<EC2_PUBLIC_IP>
```
Type `yes` when prompted to trust the host fingerprint. You should see an `ubuntu@ip-...:~$` prompt.

---

## Step 3 — Clone Your Repository on EC2

On the EC2 server:
```bash
sudo mkdir -p /opt/researchlens
sudo chown -R ubuntu:ubuntu /opt/researchlens
git clone https://github.com/jaivignesh24/<your-repo-name>.git /opt/researchlens/app
cd /opt/researchlens/app
```

---

## Step 4 — Install Docker & Docker Compose and Create Secure `.env`

Use the included bootstrap script (pass your Docker Hub username if your CI/CD pipeline has already published images to Docker Hub):
```bash
chmod +x scripts/ec2_setup.sh
./scripts/ec2_setup.sh <your-dockerhub-username>
```
*(Or omit `<your-dockerhub-username>` if you want to build images directly on EC2.)*

Then **log out and log back in once** so your `ubuntu` user picks up the `docker` group:
```bash
exit
```
Reconnect with the same `ssh` command from Step 2, then return to the app folder:
```bash
cd /opt/researchlens/app
```

Verify Docker and Docker Compose v2:
```bash
docker --version
docker compose version
```

---

## Step 5 — Configure Environment Variables Securely (Keep API Key Secret!)

The script created `.env` with strict owner-only permissions (`chmod 600 .env`). Edit it with `nano`:
```bash
nano .env
```

Set at minimum:
```dotenv
# Optional: leave blank for offline extractive mode, or paste your Gemini key here
GEMINI_API_KEY=your_real_gemini_key_here
GEMINI_MODEL=gemini-1.5-flash

# Fast deterministic offline embeddings
EMBED_BACKEND=hash

# Change default Grafana password before any internet-facing deployment!
GRAFANA_ADMIN_USER=admin
GRAFANA_ADMIN_PASSWORD=choose_a_strong_password_here

# Set ONLY when pulling prebuilt images from Docker Hub:
BACKEND_IMAGE=<your-dockerhub-username>/researchlens-backend:latest
FRONTEND_IMAGE=<your-dockerhub-username>/researchlens-frontend:latest
```
Save in `nano`: press **Ctrl+O**, **Enter**, then **Ctrl+X**.

Confirm permissions and that `.env` is ignored by Git:
```bash
chmod 600 .env
ls -la .env
git status
```
`git status` must **never** list `.env`.

---

## Step 6 — Pull Images & Run All Containers

### Option A: Pull Prebuilt Images from Docker Hub (Recommended)
If your Docker Hub repos are **private**, log in first with a **Read-only Access Token** (not your Docker Hub password):
```bash
docker login -u <your-dockerhub-username>
```
Pull and start the stack:
```bash
docker compose pull backend frontend
docker compose up -d --no-build
```

### Option B: Build Directly on EC2 (If Images Aren't on Docker Hub Yet)
```bash
docker compose up --build -d
```

Check container status (wait ~30–60 seconds until all 7 show `healthy`):
```bash
docker compose ps
docker compose logs --tail=50 backend
```

---

## Step 7 — Verify the Live Application via Public IP

From EC2 first:
```bash
curl -sf http://127.0.0.1/nginx-health
curl -sf http://127.0.0.1/api/health
python3 scripts/smoke_test.py --base-url http://127.0.0.1:8000
```

Then open in **your computer's browser**:
- **Streamlit UI (public):** `http://<EC2_PUBLIC_IP>`
- **Backend Health (via Nginx):** `http://<EC2_PUBLIC_IP>/api/health`
- **Grafana (only if port 3000 is open to My IP):** `http://<EC2_PUBLIC_IP>:3000` (use the `GRAFANA_ADMIN_PASSWORD` from `.env`)

Upload 2–3 text-selectable research PDFs, enter a project title, click **Run agents**, verify all 4 tabs (`Ranking`, `Summaries`, `Comparison`, `Research gaps`), and download the `.md` report.

---

## Step 8 — Enable Automated CI/CD Updates to EC2 (Optional)

In your GitHub repository go to **Settings → Secrets and variables → Actions → New repository secret** and add:
- `DOCKERHUB_USERNAME` — your Docker Hub username
- `DOCKERHUB_TOKEN` — Docker Hub Read/Write Access Token
- `EC2_HOST` — `<EC2_PUBLIC_IP>`
- `EC2_USER` — `ubuntu`
- `EC2_SSH_KEY` — full contents of `researchlens-key.pem`
- *(Optional)* `EC2_KNOWN_HOSTS` — output of `ssh-keyscan -H <EC2_PUBLIC_IP>`

Every future push to `main` automatically tests, builds, scans, pushes `sha-<commit>` images to Docker Hub, SSHs into `/opt/researchlens/app`, pulls the new images, restarts containers, and verifies `/health/ready`.

---

## Step 9 — Optional: Provision EC2 with Terraform

Instead of clicking through the AWS Console:
```bash
cd terraform
cp terraform.tfvars.example terraform.tfvars
# Edit terraform.tfvars (set key_pair_name, repo_url, allowed_admin_cidrs, optional dockerhub_username)
terraform init
terraform plan
terraform apply
```
*(To avoid ongoing charges after your demo, run `terraform destroy`.)*

---

## Step 10 — Security Checklist & Cost Cleanup

- Never commit `.env`, `*.pem`, or `terraform.tfvars` (all excluded in `.gitignore`).
- Rotate `GEMINI_API_KEY` immediately if you ever accidentally paste it into chat, screenshots, or Git.
- After finishing your demo/viva, **Stop** or **Terminate** the EC2 instance in the AWS Console so you are not billed for idle compute or public IPv4 hours.
