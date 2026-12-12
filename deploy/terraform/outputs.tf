output "ip_publica" {
  description = "IP fija del servidor. Crear en el DNS un registro A: app -> esta IP."
  value       = aws_eip.vetvision.public_ip
}

output "ssh" {
  description = "Comando para entrar al servidor."
  value       = "ssh -i ~/.ssh/vetvision ubuntu@${aws_eip.vetvision.public_ip}"
}

output "id_instancia" {
  value = aws_instance.vetvision.id
}
