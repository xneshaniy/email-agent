#!/bin/bash

# Growtheder AI Email Agent - VPS Setup Script
# Target OS: Ubuntu 22.04 LTS

set -e

echo "------------------------------------------------"
echo "Starting VPS Setup for AI Email Agent..."
echo "------------------------------------------------"

# 1. Update System
sudo apt update && sudo apt upgrade -y

# 2. Install Python 3.12 and dependencies
sudo add-apt-repository ppa:deadsnakes/ppa -y
sudo apt update
sudo apt install python3.12 python3.12-venv python3.12-dev -y
sudo apt install build-essential libssl-dev libffi-dev python3-setuptools -y
sudo apt install curl git nginx -y

# 3. Install Node.js & PM2 (for process management)
curl -fsSL https://deb.nodesource.com/setup_20.x | sudo -E bash -
sudo apt install -y nodejs
sudo npm install -g pm2

# 4. Install MySQL Client (and server just in case)
sudo apt install mysql-server -y

# 5. Setup Project Directory
mkdir -p ~/email-agent
# (Code upload will happen separately via SFTP/Git)

# 6. Setup Virtual Environment
python3.12 -m venv ~/email-agent/venv
source ~/email-agent/venv/bin/activate
# pip install -r requirements.txt (will be run after code upload)

echo "------------------------------------------------"
echo "System dependencies installed successfully."
echo "Next steps:"
echo "1. Upload your code to ~/email-agent on this VPS."
echo "2. Run: source ~/email-agent/venv/bin/activate && pip install -r ~/email-agent/requirements.txt"
echo "3. Configure your .env file on the server."
echo "4. I will provide the Nginx and PM2 configuration next."
echo "------------------------------------------------"
