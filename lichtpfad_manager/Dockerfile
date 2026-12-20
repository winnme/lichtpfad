FROM node:24-bookworm-slim AS ui
WORKDIR /ui
COPY package*.json ./
RUN npm ci
COPY index.html tsconfig.json vite.config.ts ./
COPY src/ src/
RUN npm run build
FROM python:3.13-slim
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY server.py vendor_codec.py vendor_simulation.py roster.py recovery.py administration.py discovery.py dfu.py bluez_probe.py steinel.py mesh_setup.py lpcfg.py portable.py editor.py profile_runtime.py journal.py gateway_config.py live_reference.py .
COPY --from=ui /ui/dist dist
CMD ["uvicorn", "server:app", "--host", "0.0.0.0", "--port", "8099", "--no-proxy-headers", "--no-access-log"]
