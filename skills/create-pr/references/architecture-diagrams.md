# Architecture diagrams

Adapted from CodelyTV's `create-pull-request` skill (MIT): https://github.com/CodelyTV/agent-harness/tree/main/.agents/skills/create-pull-request

Write the diagrams as Mermaid code blocks in the body. GitHub renders them, so they need no upload.

## Read both sides

Draw from the code, never from memory: `git show <base>:<path>` for Before, the working tree for After. Draw only the components the diff touches, about 12 nodes at most, and one pair for each affected flow.

## Layout

```markdown
<one sentence: what the reviewer must notice>

🟩 added · 🟥 removed (Before only) · 🟨 changed

**Before**

(Mermaid block)

**After**

(Mermaid block)
```

- Before above After. Mermaid does not render inside a table.
- Same node ids and labels on both sides, so the reviewer sees what moved.
- Write the legend once, above the first pair, and translate it with the rest of the body.
- A new flow with no Before gets only After, all of it marked as added.

## Pick the diagram

| The change is about…                         | Diagram           |
| -------------------------------------------- | ----------------- |
| A decision or a routing flow                 | `flowchart TD`    |
| The order of messages between components     | `sequenceDiagram` |
| The structure or the dependencies of modules | `flowchart LR`    |

## Colors

### Flowcharts

Declare only the classes the diagram uses:

```text
classDef added fill:#dafbe1,stroke:#1a7f37,color:#0f3d1e
classDef removed fill:#ffebe9,stroke:#cf222e,stroke-dasharray:5 5,color:#82071e
classDef changed fill:#fff8c5,stroke:#9a6700,color:#4d2d00
```

Color the edges with `linkStyle`. An edge's index is its position in the diagram, from 0, in the order the edges are written:

```text
linkStyle 0,1 stroke:#1a7f37,stroke-width:2px
linkStyle 2 stroke:#cf222e,stroke-width:2px,stroke-dasharray:5 5
linkStyle 3 stroke:#9a6700,stroke-width:2px
```

### Sequence diagrams

They have no classes. Wrap the messages in a colored `rect`:

```text
rect rgb(218, 251, 225)   added
rect rgb(255, 235, 233)   removed (Before only)
rect rgb(255, 248, 197)   changed
```

## Examples

### Order of messages: `sequenceDiagram`

The Stripe webhook now ignores a repeated event and no longer waits for the welcome email.

**Before**

```mermaid
sequenceDiagram
  participant S as Stripe
  participant C as StripeWebhookController
  participant W as SendWelcomeEmail
  S->>C: invoice.paid evt_1
  C->>W: handle (sync)
  C-->>S: 200 after 12 s
  rect rgb(255, 235, 233)
    S->>C: retry invoice.paid evt_1
    C->>W: handle again
  end
```

**After**

```mermaid
sequenceDiagram
  participant S as Stripe
  participant C as StripeWebhookController
  participant P as ProcessedStripeEvents
  participant W as SendWelcomeEmail
  S->>C: invoice.paid evt_1
  rect rgb(218, 251, 225)
    C->>P: wasProcessed(evt_1)?
    P-->>C: no
  end
  C-->>S: 200 in 180 ms
  rect rgb(255, 248, 197)
    C-)W: handle (async)
  end
  rect rgb(218, 251, 225)
    S->>C: retry invoice.paid evt_1
    C->>P: wasProcessed(evt_1)?
    P-->>C: yes
    C-->>S: 200 already_processed
  end
```

### Dependencies: `flowchart LR`

`Checkout` no longer calls the invoicing services. A new module listens to `PaymentSucceeded`.

**Before**

```mermaid
flowchart LR
  CC[CheckoutController] --> CO[Checkout]
  CO --> SP[StripePaymentGateway]
  CO --> IG[InvoicePdfGenerator]
  CO --> M[Mailer]
  classDef changed fill:#fff8c5,stroke:#9a6700,color:#4d2d00
  class CO changed
  linkStyle 2,3 stroke:#cf222e,stroke-width:2px,stroke-dasharray:5 5
```

**After**

```mermaid
flowchart LR
  CC[CheckoutController] --> CO[Checkout]
  CO --> SP[StripePaymentGateway]
  CO --> EB[EventBus]
  EB -->|PaymentSucceeded| GI
  subgraph invoicing [invoicing module]
    GI[GenerateInvoiceOnPaymentSucceeded] --> IG[InvoicePdfGenerator]
    GI --> M[Mailer]
  end
  classDef added fill:#dafbe1,stroke:#1a7f37,color:#0f3d1e
  classDef changed fill:#fff8c5,stroke:#9a6700,color:#4d2d00
  class EB,GI added
  class CO changed
  linkStyle 2,3 stroke:#1a7f37,stroke-width:2px
  linkStyle 4,5 stroke:#9a6700,stroke-width:2px
```

A decision flow is the same as the `flowchart LR` case with `flowchart TD` and decision nodes (`B{Has saved progress?}`).

## Check before publishing

- Quote a label with parentheses, slashes, colons or other special characters: `E{"Saved progress? (GET /lessons/:id/progress)"}`.
- If `npx` is available, render each diagram first: `npx -y @mermaid-js/mermaid-cli -i diagram.mmd -o "$TMPDIR/diagram.svg"`. A syntax error stops the command.
- After the PR exists, open it and check that every diagram renders.
