import os
import boto3
from datetime import datetime, timezone

dynamodb = boto3.resource("dynamodb")
sns = boto3.client("sns")

table = dynamodb.Table(os.environ["TABLE_NAME"])
topic_arn = os.environ["SNS_TOPIC_ARN"]

# Enhancement 2: Dynamic platform buffers (in minutes)
TRANSFER_BUFFERS = {
    "same_platform": 8,
    "footbridge": 15,
    "wheelchair_assistance": 25,
}

# Enhancement 1: Stale-update threshold and extra fog safety buffer
STALE_THRESHOLD_MINS = 30
STALE_EXTRA_BUFFER_MINS = 10


def lambda_handler(event, context):
    response = table.scan()
    trips = response.get("Items", [])
    now = datetime.now(timezone.utc)

    alerts_triggered = 0

    for trip in trips:
        if trip.get("alertSent"):
            continue

        arr = datetime.fromisoformat(trip["leg1ScheduledArrival"].replace("Z", "+00:00"))
        dep = datetime.fromisoformat(trip["leg2ScheduledDeparture"].replace("Z", "+00:00"))
        scheduled_gap = (dep - arr).total_seconds() / 60

        delay = float(trip.get("delayMins", 0))

        # Dynamic platform buffer based on transferType (falls back to platformBufferMins or 15)
        transfer_type = trip.get("transferType", "").lower()
        if transfer_type in TRANSFER_BUFFERS:
            platform_buffer = float(TRANSFER_BUFFERS[transfer_type])
        else:
            platform_buffer = float(trip.get("platformBufferMins", 15))

        # Stale-update check based on lastUpdated ISO timestamp
        is_stale = False
        stale_note = ""
        last_updated_str = trip.get("lastUpdated")
        if last_updated_str:
            last_updated = datetime.fromisoformat(last_updated_str.replace("Z", "+00:00"))
            mins_since_update = (now - last_updated).total_seconds() / 60
            if mins_since_update > STALE_THRESHOLD_MINS:
                is_stale = True
                platform_buffer += STALE_EXTRA_BUFFER_MINS
                stale_note = (
                    f"\n⚠️ Stale Update Warning: Feed last updated "
                    f"{int(mins_since_update)} min ago (+{STALE_EXTRA_BUFFER_MINS} min fog buffer added)."
                )

        remaining_gap = scheduled_gap - delay

        if remaining_gap < platform_buffer:
            msg = (
                f"Fog Mode Alert for {trip['tripId']}!\n"
                f"Train {trip['leg1Train']} is delayed by {int(delay)} min.\n"
                f"Transfer type: {transfer_type or 'standard'}\n"
                f"Remaining transfer window: {int(remaining_gap)} min "
                f"(needed: {int(platform_buffer)} min)."
                f"{stale_note}\n"
                f"Next service: {trip.get('nextAvailableService', 'Check station board')}"
            )

            sns.publish(
                TopicArn=topic_arn,
                Subject="Train Connection At Risk - Fog Mode",
                Message=msg,
            )

            table.update_item(
                Key={"tripId": trip["tripId"]},
                UpdateExpression="SET alertSent = :val",
                ExpressionAttributeValues={":val": True},
            )
            alerts_triggered += 1

    return {"statusCode": 200, "alertsTriggered": alerts_triggered}
