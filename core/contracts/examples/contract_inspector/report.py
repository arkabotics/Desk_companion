"""Render the fixture run as one offline, dependency-free HTML document."""

import json
from html import escape
from pathlib import Path
from string import Template

from .scenario import MockConsumer, Receipt, run_demo

_TEMPLATE = Path(__file__).with_name("report_template.html")


def _message_card(receipt: Receipt, index: int) -> str:
    packet = receipt.packet
    message = json.loads(packet.wire)
    status = "rejected" if receipt.issue is not None else "accepted"
    message_type = escape(message["message_type"])
    source = escape(message["source"]["component"])
    version = escape(message["schema_version"])
    timestamp = escape(message["timestamp"])
    correlation = escape(message["correlation_id"])
    pretty_json = escape(json.dumps(message, indent=2, ensure_ascii=False, sort_keys=True))
    error = ""
    if receipt.issue is not None:
        code = escape(receipt.issue.code)
        path = escape(".".join(str(segment) for segment in receipt.issue.field_path) or "$")
        detail = escape(receipt.issue.message)
        fault = packet.fault
        injected_field = ""
        explanation = ""
        if fault is not None:
            injected_path = ".<wbr>".join(escape(segment) for segment in fault.field_path)
            injected_field = f"<dt>Injected field</dt><dd><code>{injected_path}</code></dd>"
            explanation = f"<p>{escape(fault.explanation)}</p>"
        error = f"""
          <section class="error-panel" aria-labelledby="error-{index}">
            <h3 id="error-{index}">Validation rejected</h3>
            <p>{detail}</p>
            {explanation}
            <dl class="error-fields">
              <dt>Error code</dt><dd><code>{code}</code></dd>
              <dt>Validator path</dt><dd><code>{path}</code></dd>
              {injected_field}
            </dl>
          </section>"""

    return f"""
      <details class="message {status}" id="message-{index}">
        <summary>
          <span class="marker" aria-hidden="true">{"✓" if status == "accepted" else "×"}</span>
          <span class="message-heading">
            <strong>{escape(packet.title)}</strong>
            <span><code>{message_type}</code> <span aria-hidden="true">·</span> {source}</span>
          </span>
          <span class="status {status}">{status.title()}</span>
        </summary>
        <div class="message-body" id="payload-{index}">
          <dl class="metadata">
            <div><dt>Message type</dt><dd><code>{message_type}</code></dd></div>
            <div><dt>Schema version</dt><dd><code>{version}</code></dd></div>
            <div><dt>Source module</dt><dd>{source}</dd></div>
            <div><dt>Timestamp (UTC)</dt>
              <dd><time datetime="{timestamp}">{timestamp}</time></dd></div>
            <div class="correlation"><dt>Correlation ID</dt>
              <dd><code>{correlation}</code></dd></div>
          </dl>
          {error}
          <h3 id="json-{index}">Message JSON</h3>
          <pre tabindex="0" role="region"
               aria-labelledby="json-{index}"><code>{pretty_json}</code></pre>
        </div>
      </details>"""


def render_report(receipts: tuple[Receipt, ...], consumer: MockConsumer) -> str:
    """Render recorded outcomes. The delivery count comes from the mock consumer."""
    faults = []
    for index, receipt in enumerate(receipts, 1):
        fault = receipt.packet.fault
        if fault is not None and receipt.issue is not None:
            injected_path = ".<wbr>".join(escape(segment) for segment in fault.field_path)
            faults.append(
                f'<li><a href="#payload-{index}">{escape(receipt.packet.title)}</a>'
                f"<code>{injected_path}</code></li>"
            )

    document = Template(_TEMPLATE.read_text(encoding="utf-8")).substitute(
        total=len(receipts),
        accepted=sum(receipt.issue is None for receipt in receipts),
        rejected=sum(receipt.issue is not None for receipt in receipts),
        delivered=len(consumer.received),
        faults="\n".join(faults),
        messages="\n".join(
            _message_card(receipt, index) for index, receipt in enumerate(receipts, 1)
        ),
    )
    return "\n".join(line.rstrip() for line in document.splitlines()) + "\n"


def generate_report() -> str:
    """Run the same fixtures on every invocation and return the complete HTML."""
    consumer = MockConsumer()
    return render_report(run_demo(consumer), consumer)
