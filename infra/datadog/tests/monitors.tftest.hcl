mock_provider "datadog" {}

variables {
  environment = "production"
  notify      = "@slack-alfandega"
}

run "every_monitor_is_actionable" {
  command = plan
  assert {
    condition = alltrue([
      for key, monitor in datadog_monitor.this :
      strcontains(monitor.message, "#${key}") && strcontains(monitor.message, var.notify)
    ])
    error_message = "Each monitor must link its runbook and notify someone."
  }
  assert {
    condition     = alltrue([for monitor in datadog_monitor.this : strcontains(monitor.query, "env:production")])
    error_message = "A monitor must only look at its own environment."
  }
}
