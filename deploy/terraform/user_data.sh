#!/bin/bash
# Se ejecuta una sola vez, como root, en el primer arranque de la instancia (cloud-init).
# Deja la maquina lista: Docker + Compose, git y 2 GB de swap (la t3.small tiene 2 GB de RAM y los
# modelos ONNX ocupan memoria: sin swap, un pico de carga puede matar el proceso por falta de memoria).
set -euxo pipefail

export DEBIAN_FRONTEND=noninteractive
apt-get update
apt-get install -y docker.io docker-compose-v2 git
systemctl enable --now docker
usermod -aG docker ubuntu

if [ ! -f /swapfile ]; then
  fallocate -l 2G /swapfile
  chmod 600 /swapfile
  mkswap /swapfile
  swapon /swapfile
  echo '/swapfile none swap sw 0 0' >> /etc/fstab
fi

mkdir -p /opt/vetvision/models
chown ubuntu:ubuntu /opt/vetvision/models
touch /var/log/vetvision-listo
