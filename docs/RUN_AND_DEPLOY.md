# SignAI: run locally, train, and deploy on Render

## 0. What is missing from this zip
No dataset, no trained model, no database. Steps 2-4 create them.

## 1. Run locally
Needs Node 22, Python 3.11, Git.
```bash
corepack enable && corepack prepare pnpm@11.25.0 --activate
python3.11 -m venv .venv
source .venv/bin/activate            # Windows: .venv\Scripts\activate
pip install -r backend/requirements.txt
pnpm install --frozen-lockfile
cp backend/.env.example backend/.env   # Windows: copy
```
Create a free Neon project (neon.tech). Copy the POOLED string (host has `-pooler`) and the DIRECT string.
Edit `backend/.env`:
```
APP_ENV=development
SECRET_KEY=<python -c "import secrets;print(secrets.token_urlsafe(48))">
DATABASE_URL=<pooled>
MIGRATION_DATABASE_URL=<direct>
COOKIE_SECURE=false
COOKIE_SAMESITE=lax
```
Create tables, then start:
```bash
pnpm migrate && pnpm dev:local        # Mac/Linux
```
Windows (PowerShell, venv active):
```powershell
$env:PYTHONPATH="backend"; alembic -c backend/alembic.ini upgrade head
uvicorn app.main:app --app-dir backend --host 127.0.0.1 --port 8000 --reload
# second terminal:
pnpm --filter signai-frontend exec vite --host 127.0.0.1 --port 3000 --strictPort
```
Open http://localhost:3000.

## 2. Convert a public image dataset to landmarks
Dataset layout: one folder per sign (folder name = label). Use a SEPARATE venv for MediaPipe:
```bash
python3.11 -m venv .venv-ml && source .venv-ml/bin/activate
pip install -r ml/requirements-optional.txt
cd ml
python images_to_jsonl.py /path/to/dataset \
  --model-asset ../frontend/public/models/hand_landmarker.task \
  --dataset-id kaggle-isl-v1 --labels 1 2 3 4 5 6 7 8 9 \
  --max-per-label 300 --mirror --output data/raw/public.jsonl
```
Drop labels with < 30 kept samples (usually two-handed signs). Optionally add your own
samples with `collect.py` (30-50 per sign) and a "neutral" label of random hand poses.

## 3. Train (main venv, so scikit-learn matches the server)
```bash
source ../.venv/bin/activate
python prepare_dataset.py data/raw/public.jsonl --output data/processed/dataset.npz --label-map label_map.json
python train.py --data data/processed/dataset.npz --label-map label_map.json --output model.joblib --unknown-threshold 0.60
python evaluate.py --data data/processed/dataset.npz --model model.joblib
mkdir -p ../backend/models && cp model.joblib label_map.json ../backend/models/
```
Local test: add to `backend/.env`
```
RECOGNITION_MODEL_PATH=backend/models/model.joblib
RECOGNITION_LABELS_PATH=backend/models/label_map.json
```
Public single-signer datasets give optimistic accuracy; verify with your own webcam.

## 4. Deploy on Render
```bash
git init && git add . && git commit -m "SignAI demo"
git branch -M main && git remote add origin https://github.com/<you>/signai.git && git push -u origin main
```
Confirm `backend/models/model.joblib` is committed and `backend/.env` is not.
Render: New > Blueprint > select repo (uses `render.yaml`), or New > Web Service > Docker with
health check `/health/ready`. Fill DATABASE_URL (pooled) and MIGRATION_DATABASE_URL (direct).
Migrations run automatically at startup. Check `/health/live`, `/health/ready`, then register and open Recognize.
Free tier sleeps after ~15 min idle; first request takes up to a minute.
