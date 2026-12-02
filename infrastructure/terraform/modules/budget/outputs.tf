output "budget_id" {
  description = "OCID of the monthly OCI budget guardrail"
  value       = oci_budget_budget.monthly_guardrail.id
}
