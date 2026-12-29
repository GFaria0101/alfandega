# Monitors for the metrics the services send. Needs a Datadog account: DD_API_KEY, DD_APP_KEY and DD_HOST.
terraform {
  required_version = ">= 1.11"
  required_providers {
    datadog = { source = "datadog/datadog", version = "~> 4.35" }
  }
}

variable "environment" {
  type = string
}

variable "notify" {
  description = "Who is told, for example @slack-alfandega or @pagerduty-alfandega."
  type        = string
}

variable "runbooks" {
  type    = string
  default = "https://github.com/GFaria0101/alfandega/blob/main/docs/runbooks.md"
}

locals {
  scope = "env:${var.environment}"
  monitors = {
    dead-letters = {
      title    = "Declarations in the dead-letter queue"
      query    = "min(last_5m):max:alfandega.queue.depth{${local.scope},queue:declarations.dead} > 0"
      critical = 0
      priority = 3
      meaning  = "A message could not be processed. Its declaration stays RECEIVED until someone acts."
    }
    outbox-stalled = {
      title    = "Accepted declarations are not reaching the queue"
      query    = "min(last_5m):max:alfandega.outbox.oldest_seconds{${local.scope}} > 60"
      critical = 60
      priority = 2
      meaning  = "The relay or RabbitMQ is down. Requests are still accepted and nothing is lost, but nothing is assessed."
    }
    queue-growing = {
      title    = "Declarations wait too long for a worker"
      query    = "min(last_10m):max:alfandega.queue.depth{${local.scope},queue:declarations.assess} > 500"
      critical = 500
      priority = 3
      meaning  = "The workers are stopped or too slow for the traffic."
    }
    api-errors = {
      title    = "The API returns server errors"
      query    = "sum(last_5m):100 * default_zero(sum:alfandega.http.requests{${local.scope},status:5*}.as_count()) / sum:alfandega.http.requests{${local.scope}}.as_count() > 2"
      critical = 2
      priority = 1
      meaning  = "More than 2% of the requests fail. During a canary, compare the version tags first."
    }
  }
}

resource "datadog_monitor" "this" {
  for_each = local.monitors
  name     = "[${var.environment}] ${each.value.title}"
  type     = "query alert"
  query    = each.value.query
  priority = each.value.priority
  message  = <<-EOT
    ${each.value.meaning}

    Runbook: ${var.runbooks}#${each.key}

    ${var.notify}
  EOT

  monitor_thresholds { critical = each.value.critical }
  # The relay reports the outbox and the queues. If it goes silent, those monitors must not stay green.
  on_missing_data     = each.key == "outbox-stalled" ? "show_and_notify_no_data" : "default"
  include_tags        = true
  require_full_window = false
  tags                = [local.scope, "service:alfandega", "managed-by:terraform"]
}

resource "datadog_service_level_objective" "accepted" {
  name = "[${var.environment}] Submissions accepted without a server error"
  type = "metric"
  query {
    numerator   = "sum:alfandega.http.requests{${local.scope},route:/v1/declarations,method:post,!status:5*}.as_count()"
    denominator = "sum:alfandega.http.requests{${local.scope},route:/v1/declarations,method:post}.as_count()"
  }
  thresholds {
    timeframe = "30d"
    target    = 99.9
    warning   = 99.95
  }
  tags = [local.scope, "service:alfandega", "managed-by:terraform"]
}
