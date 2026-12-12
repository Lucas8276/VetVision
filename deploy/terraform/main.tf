# Un servidor para VetVision AI en AWS: una EC2 t3.small con IP fija, firewall y disco cifrado.
# Usa la VPC por defecto de la region: no crea redes propias. `terraform destroy` borra todo.
# Guia paso a paso: docs/DESPLIEGUE-AWS.md

terraform {
  required_version = ">= 1.5"
  required_providers {
    aws = {
      source  = "hashicorp/aws"
      version = "~> 5.0"
    }
  }
}

provider "aws" {
  region = var.region

  default_tags {
    tags = {
      Proyecto = "vetvision"
      Gestion  = "terraform"
    }
  }
}

data "aws_vpc" "default" {
  default = true
}

data "aws_ami" "ubuntu" {
  most_recent = true
  owners      = ["099720109477"] # Canonical

  filter {
    name   = "name"
    values = ["ubuntu/images/hvm-ssd-gp3/ubuntu-noble-24.04-amd64-server-*"]
  }

  filter {
    name   = "virtualization-type"
    values = ["hvm"]
  }
}

resource "aws_key_pair" "vetvision" {
  key_name   = "${var.nombre}-clave"
  public_key = file(pathexpand(var.ruta_clave_publica))
}

resource "aws_security_group" "vetvision" {
  name        = "${var.nombre}-sg"
  description = "HTTP y HTTPS publicos; SSH solo desde la IP del equipo"
  vpc_id      = data.aws_vpc.default.id

  ingress {
    description = "SSH solo desde la IP indicada"
    from_port   = 22
    to_port     = 22
    protocol    = "tcp"
    cidr_blocks = [var.ssh_cidr]
  }

  ingress {
    description = "HTTP (Caddy redirige a HTTPS y valida el certificado)"
    from_port   = 80
    to_port     = 80
    protocol    = "tcp"
    cidr_blocks = ["0.0.0.0/0"]
  }

  ingress {
    description = "HTTPS"
    from_port   = 443
    to_port     = 443
    protocol    = "tcp"
    cidr_blocks = ["0.0.0.0/0"]
  }

  egress {
    from_port   = 0
    to_port     = 0
    protocol    = "-1"
    cidr_blocks = ["0.0.0.0/0"]
  }
}

resource "aws_instance" "vetvision" {
  ami                    = data.aws_ami.ubuntu.id
  instance_type          = var.tipo_instancia
  key_name               = aws_key_pair.vetvision.key_name
  vpc_security_group_ids = [aws_security_group.vetvision.id]
  user_data              = file("${path.module}/user_data.sh")

  # Solo IMDSv2: una app web comprometida no podria leer credenciales de la instancia con un GET simple.
  metadata_options {
    http_endpoint = "enabled"
    http_tokens   = "required"
  }

  root_block_device {
    volume_type = "gp3"
    volume_size = var.disco_gb
    encrypted   = true
  }

  tags = { Name = var.nombre }
}

# IP fija: el registro DNS de app.vetvision.com.ar apunta aca y no cambia si se reinicia la instancia.
resource "aws_eip" "vetvision" {
  instance = aws_instance.vetvision.id
  domain   = "vpc"
  tags     = { Name = "${var.nombre}-ip" }
}

# Alerta de gasto: avisa por correo al llegar al 80 % del presupuesto del mes y si se PREVE superarlo.
# Es un aviso, no un freno: AWS no apaga nada solo. Lo que frena el cobro es `terraform destroy`.
resource "aws_budgets_budget" "mensual" {
  name         = "${var.nombre}-mensual"
  budget_type  = "COST"
  limit_amount = tostring(var.presupuesto_usd)
  limit_unit   = "USD"
  time_unit    = "MONTHLY"

  notification {
    comparison_operator        = "GREATER_THAN"
    threshold                  = 80
    threshold_type             = "PERCENTAGE"
    notification_type          = "ACTUAL"
    subscriber_email_addresses = [var.email_alertas]
  }

  notification {
    comparison_operator        = "GREATER_THAN"
    threshold                  = 100
    threshold_type             = "PERCENTAGE"
    notification_type          = "FORECASTED"
    subscriber_email_addresses = [var.email_alertas]
  }
}
