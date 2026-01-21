# Webhook Notification Setup

## Overview
The system now sends webhook notifications when question generation completes. This allows you to get instant notifications and start the next chapter quickly.

## Setup Instructions

### 1. Add Webhook URL to .env

Add your Make.com webhook URL to the `.env` file:

```env
WEBHOOK_URL=https://hook.us1.make.com/your-webhook-url-here
```

### 2. Install Dependencies

If you haven't already, install the `requests` library:

```bash
pip install requests
```

Or install all dependencies:

```bash
pip install -r requirements.txt
```

### 3. Webhook Payload Format

The webhook sends a JSON payload with the following structure:

```json
{
  "event": "question_generation_complete",
  "timestamp": "2026-01-07T12:00:00.000000",
  "chapter": {
    "number": "1",
    "name": "NEGP volume 1-Ch 1"
  },
  "statistics": {
    "requested": 30,
    "approved": 22,
    "needs_review": 8,
    "acceptance_rate": 73.3
  },
  "status": "success",
  "pipeline_stats": {
    "stage1": {
      "success": 30,
      "failed": 0
    },
    "stage2": {
      "success": 30,
      "failed": 0
    },
    "stage3": {
      "success": 30,
      "failed": 0
    }
  }
}
```

### 4. Make.com Webhook Configuration

In Make.com, you can:
- Set up a webhook trigger to receive the notification
- Use the payload data to:
  - Send notifications (email, Slack, etc.)
  - Update spreadsheets
  - Trigger other automations
  - Log completion status

### 5. Optional Configuration

The webhook is **optional** - if `WEBHOOK_URL` is not set in `.env`, the system will simply skip sending the notification and continue normally.

## Testing

To test the webhook, you can:
1. Set up a test webhook URL (e.g., using webhook.site or Make.com)
2. Run a small generation (e.g., 5 questions)
3. Check if the webhook receives the notification

## Troubleshooting

- **No notification received**: Check that `WEBHOOK_URL` is set correctly in `.env`
- **Import error**: Install requests with `pip install requests`
- **Connection error**: Check your internet connection and webhook URL validity
- **Timeout**: The webhook has a 10-second timeout; if it fails, the process continues normally

## Notes

- Webhook failures do not stop the generation process
- The notification is sent after all steps complete successfully
- The webhook includes all relevant statistics for tracking progress

