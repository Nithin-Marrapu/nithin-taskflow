# Deploying Kairo to a local VM

These steps host the app on an Ubuntu VM (for example on Nutanix AHV) so anyone on the network can open
`http://<VM-IP>`. Examples use `172.16.8.33`; replace it with your VM's IP.

## 1. Install Docker on the VM

```bash
ssh nithin@172.16.8.33

sudo apt update
sudo apt install -y docker.io docker-compose-v2 git
sudo usermod -aG docker $USER   # run docker without sudo
exit                            # log out and back in for the group change to apply
```

Check: `docker run --rm hello-world`

## 2. Get the code onto the VM

**Option A: from GitHub/GitLab**
```bash
git clone https://github.com/<you>/taskflow.git ~/taskflow
cd ~/taskflow
```

**Option B: copy from your laptop (no Git server needed)**
```bash
# on your laptop
scp -r taskflow nithin@172.16.8.33:~/
```

## 3. Configure and start

```bash
cd ~/taskflow
cp .env.example .env
nano .env        # set POSTGRES_PASSWORD, JWT_SECRET_KEY (openssl rand -hex 32), FIRST_ADMIN_PASSWORD
docker compose up -d --build
```

Check it's running:
```bash
docker compose ps                         # all three services "running", backend "healthy"
curl http://localhost/api/health          # {"status":"ok","database":"connected"}
```

Open **http://172.16.8.33** from any machine on the network.

If the VM has a firewall: `sudo ufw allow 80/tcp`.

### Post alerts to Microsoft Teams (optional)
In the Teams channel: **⋯ → Workflows → "Post to a channel when a webhook request is received"** (or add an Incoming
Webhook), copy the URL, then add to `~/nithin-taskflow/.env` and run `docker compose up -d --build`:
```
TEAMS_WEBHOOK_URL=<the URL>
TEAMS_MIN_SEVERITY=warning
PUBLIC_URL=http://172.16.8.33
```
Check it with **Nutanix Ops → Send test message**.

### Connect Kairo to Prism Central (optional)
Add to `~/nithin-taskflow/.env` on the VM, then `docker compose up -d --build`:
```
PRISM_URL=https://172.16.0.252:9440
PRISM_USERNAME=<service account>
PRISM_PASSWORD=<password>
```
Check it from the VM: `curl -k -u USER https://172.16.0.252:9440/api/monitoring/v4.0/serviceability/alerts?\$limit=1`.
If that returns 404, your Prism Central uses an older v4 path: set `PRISM_ALERTS_PATH=/api/monitoring/v4.0.b1/serviceability/alerts`.

## 4. Updating after code changes

```bash
cd ~/taskflow
git pull
docker compose up -d --build   # rebuilds only what changed; data is kept
```

## 5. Optional: auto-deploy on `git push` (local Git server on the VM)

This makes the VM its own Git remote. Pushing to it rebuilds and restarts the app automatically.

**On the VM:**
```bash
# A "bare" repository receives pushes
git init --bare ~/taskflow.git

# The hook that runs after each push
cp ~/taskflow/deploy/post-receive ~/taskflow.git/hooks/post-receive
chmod +x ~/taskflow.git/hooks/post-receive
```

**On your laptop**, add the VM as a second remote and push:
```bash
git remote add vm nithin@172.16.8.33:~/taskflow.git
git push vm main
```

The push output shows the hook checking out the code and running `docker compose up -d --build`.
You can keep GitHub as `origin` for CI and use `vm` for deployment.

## 6. Backups

```bash
# Save the database to a file
docker compose exec db pg_dump -U taskflow taskflow > backup_$(date +%F).sql

# Restore it
cat backup_2026-12-24.sql | docker compose exec -T db psql -U taskflow taskflow
```

## Useful commands

| Task | Command |
|---|---|
| See logs | `docker compose logs -f backend` |
| Restart | `docker compose restart` |
| Stop (keep data) | `docker compose down` |
| Stop and delete data | `docker compose down -v` |
| Open a database shell | `docker compose exec db psql -U taskflow taskflow` |
