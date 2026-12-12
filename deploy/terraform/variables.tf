variable "region" {
  description = "Region de AWS. sa-east-1 (Sao Paulo) es la mas cercana a Argentina."
  type        = string
  default     = "sa-east-1"
}

variable "nombre" {
  description = "Prefijo para nombrar los recursos."
  type        = string
  default     = "vetvision"
}

variable "tipo_instancia" {
  description = "Tipo de instancia. t3.small = 2 vCPU y 2 GB de RAM (el minimo comodo para 3 o 4 modelos ONNX)."
  type        = string
  default     = "t3.small"
}

variable "disco_gb" {
  description = "Tamaño del disco raiz en GB (sistema, imagenes Docker, base SQLite e imagenes de estudios)."
  type        = number
  default     = 30
}

variable "ssh_cidr" {
  description = "Tu IP publica en formato CIDR, por ejemplo 190.1.2.3/32. Solo esa IP podra entrar por SSH. Sin valor por defecto a proposito: no se abre el 22 a todo internet."
  type        = string

  validation {
    condition     = can(cidrhost(var.ssh_cidr, 0)) && var.ssh_cidr != "0.0.0.0/0"
    error_message = "ssh_cidr debe ser un CIDR valido y distinto de 0.0.0.0/0 (ej.: 190.1.2.3/32)."
  }
}

variable "ruta_clave_publica" {
  description = "Ruta a la clave publica SSH (ssh-keygen -t ed25519 -f ~/.ssh/vetvision)."
  type        = string
  default     = "~/.ssh/vetvision.pub"
}

variable "email_alertas" {
  description = "Correo al que AWS avisa cuando el gasto del mes se acerca al presupuesto."
  type        = string

  validation {
    condition     = can(regex("^[^@\\s]+@[^@\\s]+\\.[^@\\s]+$", var.email_alertas))
    error_message = "email_alertas debe ser un correo valido."
  }
}

variable "presupuesto_usd" {
  description = "Presupuesto mensual en USD para toda la cuenta; a partir de ahi se envian las alertas."
  type        = number
  default     = 25
}
