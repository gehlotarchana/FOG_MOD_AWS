# Fog Mode — Serverless Train Connection Alert System
Serverless AWS train connection alert system for foggy conditions using EventBridge, Lambda, DynamoDB, and SNS.


**Fog Mode** is an event-driven AWS serverless application that monitors two-leg train journeys during winter fog delays. It automatically evaluates whether a delayed first train puts a connecting transfer at risk and sends a proactive email alert with the remaining transfer window, dynamic buffer requirements, stale-data warnings, and the next available service.

---

## Problem Statement

When traveling across two connecting trains in foggy conditions, delays on the first leg can quietly eat into your platform transfer buffer. Manually refreshing patchy train updates is stressful and unreliable.

**The Hard Part:** Deciding *when* to send an alert when train updates are patchy and the time required to change platforms varies—while ensuring fault tolerance and avoiding duplicate spam notifications for the same trip.

---

## Key Features

- **Automated Polling:** Runs every 5 minutes via Amazon EventBridge Scheduler with no manual intervention.
- **Dynamic Platform Buffers:** Automatically adjusts required transfer time based on station transfer type (`same_platform`: 8 min, `footbridge`: 15 min, `wheelchair_assistance`: 25 min), falling back to `platformBufferMins` or 15 min.
- **Stale-Update Handling:** Tracks `lastUpdated` timestamps. If train status data is older than 30 minutes, an extra **+10 min fog safety buffer** is added and a stale-update warning is included in the alert email.
- **Deduplication:** Updates `alertSent = true` in DynamoDB immediately after publishing an alert so travelers are not spammed on subsequent 5-minute runs.
- **Fault Tolerance:** Configured with an EventBridge Scheduler retry policy (2 retry attempts, 10-minute max event age) and an Amazon SQS Dead-Letter Queue (`FogModeDLQ`) to capture failed invocations.

---

## Architecture

```text
Amazon EventBridge Scheduler (FogModePollSchedule — every 5 min)
        │  └── Retry Policy (2 attempts, 10 min max age) ──► Amazon SQS (FogModeDLQ)
        ▼
AWS Lambda (CheckFogModeConnections — Python)
        │
        ├──► Reads & updates trip state in Amazon DynamoDB (FogModeTrips)
        │
        └──► Sends alert email via Amazon SNS (FogModeAlerts)
```
### AWS Services Used

| Service | Resource Name | Purpose |
| :--- | :--- | :--- |
| **Amazon EventBridge** | `FogModePollSchedule` | Recurring 5-minute schedule triggering the Lambda check automatically |
| **AWS Lambda** | `CheckFogModeConnections` | Evaluates transfer gaps, dynamic buffers, and stale-update risk; prevents duplicate alerts |
| **Amazon DynamoDB** | `FogModeTrips` | Stores two-leg trip schedules, delays, transfer types, timestamps, and `alertSent` state |
| **Amazon SNS** | `FogModeAlerts` | Publishes email notifications when a connection is at risk |
| **Amazon SQS** | `FogModeDLQ` | Standard dead-letter queue capturing failed scheduled invocations for inspection |

- **AWS Region:** `ap-southeast-2` (Asia Pacific — Sydney)

---

## Data Model (`FogModeTrips`)

- **Partition Key:** `tripId` (String)

Sample item:

```json
{
  "tripId": "TRIP-002",
  "leg1Train": "12305",
  "leg1ScheduledArrival": "2026-12-18T14:00:00Z",
  "leg2Train": "12306",
  "leg2ScheduledDeparture": "2026-12-18T14:30:00Z",
  "transferType": "footbridge",
  "delayMins": 10,
  "lastUpdated": "2026-12-18T10:00:00Z",
  "alertSent": false,
  "nextAvailableService": "12308 departing at 16:30"
}
```
---

## How It Works

1. **Scheduled Polling:** Every 5 minutes, **EventBridge Scheduler** invokes `CheckFogModeConnections`. If an invocation fails, it retries up to 2 times within a 10-minute window before routing the event to `FogModeDLQ`.

2. **Trip Scanning & Deduplication:** Lambda scans `FogModeTrips` in DynamoDB and skips any trip where `alertSent` is already `true`.

3. **Dynamic Buffer Selection:** Lambda sets the base transfer buffer from `transferType` (`same_platform`: 8 min, `footbridge`: 15 min, `wheelchair_assistance`: 25 min).

4. **Stale-Update Check:** Lambda compares `lastUpdated` against the current UTC time. If more than 30 minutes have passed, it adds a **+10 min** fog safety buffer and attaches a warning note.

5. **Transfer Window Calculation:** Lambda computes `Remaining Gap = (Leg 2 Departure - Leg 1 Arrival) - Delay`. If `Remaining Gap < Required Buffer`, the connection is flagged as at risk.

6. **Alerting & State Update:** Lambda publishes the alert to `FogModeAlerts` (SNS) and updates `alertSent = true` in DynamoDB.

---

## Environment Variables (Lambda)

| Variable | Value |
| :--- | :--- |
| `TABLE_NAME` | `FogModeTrips` |
| `SNS_TOPIC_ARN` | `arn:aws:sns:ap-southeast-2:<ACCOUNT_ID>:FogModeAlerts` |

---

## Sample Alert Output

```text
Subject: Train Connection At Risk - Fog Mode

Fog Mode Alert for TRIP-002!
Train 12305 is delayed by 10 min.
Transfer type: footbridge
Remaining transfer window: 20 min (needed: 25 min).
⚠️ Stale Update Warning: Feed last updated 245 min ago (+10 min fog buffer added).
Next service: 12308 departing at 16:30
```

---

## Future Enhancements

- **Live Train API Integration:** Replace simulated DynamoDB delay updates with a live rail status API.
- **Frontend Dashboard:** Add an AWS Amplify web interface so travelers can enter their trips directly instead of adding items in the DynamoDB console.

---

## AI Tools Used

- **ChatGPT:** Used for AWS configuration guidance.

---

## AWS Free Tier

Built and deployed entirely within the **AWS Free Tier** in `ap-southeast-2` (Sydney) using EventBridge Scheduler, Lambda, DynamoDB, SNS, and SQS.




