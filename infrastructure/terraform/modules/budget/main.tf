# OCI Always Free cost guardrail: triggers an email if monthly spend hits threshold.

resource "oci_budget_budget" "monthly_guardrail" {
  compartment_id = var.tenancy_ocid
  amount         = var.budget_amount
  reset_period   = "MONTHLY"
  display_name   = "${var.name_prefix}-free-tier-guardrail"
  description    = "Alert if OCI monthly charges ever reach or exceed threshold"
  target_type    = "COMPARTMENT"
  targets        = [var.compartment_ocid]
}

resource "oci_budget_alert_rule" "spend_alert" {
  budget_id      = oci_budget_budget.monthly_guardrail.id
  threshold      = 1
  threshold_type = "PERCENTAGE"
  type           = "ACTUAL"
  display_name   = "${var.name_prefix}-budget-alert-1pct"
  recipients     = var.alert_email
  message        = "OCI DesignDojo compartment spend hit threshold (${var.budget_amount}). Verify Always Free shapes."
}

resource "oci_budget_alert_rule" "forecast_alert" {
  budget_id      = oci_budget_budget.monthly_guardrail.id
  threshold      = 100
  threshold_type = "PERCENTAGE"
  type           = "FORECAST"
  display_name   = "${var.name_prefix}-budget-forecast-100pct"
  recipients     = var.alert_email
  message        = "OCI DesignDojo compartment spend is FORECAST to exceed threshold (${var.budget_amount}) this month. Verify Always Free shapes."
}
