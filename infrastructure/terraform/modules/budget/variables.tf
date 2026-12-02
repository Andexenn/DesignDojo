variable "tenancy_ocid" {
  description = "OCI Tenancy OCID (budgets live in root tenancy compartment)"
  type        = string
}

variable "compartment_ocid" {
  description = "Monitored target OCI Compartment OCID"
  type        = string
}

variable "name_prefix" {
  description = "Display name prefix for budget resources"
  type        = string
  default     = "designdojo"
}

variable "alert_email" {
  description = "Email address for monthly cost-guardrail alerts"
  type        = string
}

variable "budget_amount" {
  description = "Monthly OCI spend threshold in currency units"
  type        = number
  default     = 1
}
