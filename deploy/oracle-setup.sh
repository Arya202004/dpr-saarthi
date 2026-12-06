#!/bin/bash
# DPR Saarthi on an Ubuntu VM (Oracle Always Free or any VPS). Run once:  bash oracle-setup.sh
# Optional: DOMAIN=your.duckdns.org bash oracle-setup.sh   (gets automatic HTTPS via Caddy)
set -e
sudo apt-get update
sudo apt-get install -y python3-venv python3-pip git tesseract-ocr libgl1 libglib2.0-0
[ -d ~/dpr-saarthi ] || git clone https://github.com/Arya202004/dpr-saarthi.git ~/dpr-saarthi
cd ~/dpr-saarthi && git pull
python3 -m venv .venv && .venv/bin/pip install -r requirements.txt
mkdir -p store
[ -f ~/dpr-saarthi.env ] || { echo "GEMINI_API_KEY=" > ~/dpr-saarthi.env; echo ">> Put your key in ~/dpr-saarthi.env, then: sudo systemctl restart dpr-saarthi"; }
sudo tee /etc/systemd/system/dpr-saarthi.service >/dev/null <<EOF
[Unit]
Description=DPR Saarthi
After=network.target
[Service]
User=$USER
WorkingDirectory=$HOME/dpr-saarthi
EnvironmentFile=$HOME/dpr-saarthi.env
Environment=PORT=8080
ExecStart=$HOME/dpr-saarthi/.venv/bin/gunicorn -w 1 --threads 8 -t 300 -b 0.0.0.0:8080 server.app:app
Restart=always
[Install]
WantedBy=multi-user.target
EOF
sudo systemctl daemon-reload && sudo systemctl enable --now dpr-saarthi
# open the OS firewall (Oracle images block ports by default); also open 80/443/8080 in the VCN security list
sudo iptables -I INPUT -p tcp -m multiport --dports 80,443,8080 -j ACCEPT || true
if [ -n "$DOMAIN" ]; then
  sudo apt-get install -y caddy
  printf '%s {\n  reverse_proxy localhost:8080\n}\n' "$DOMAIN" | sudo tee /etc/caddy/Caddyfile >/dev/null
  sudo systemctl restart caddy
fi
echo "Done. Health check: curl localhost:8080/api/health"
