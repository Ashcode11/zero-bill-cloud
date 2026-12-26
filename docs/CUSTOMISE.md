# Make it yours

You can change this lab at three levels. Start with the first one.

## 1. Change the story and the numbers (no code)

```bash
cp templates/lunch.json templates/my-story.json
# edit templates/my-story.json
bash scripts/20-dashboard.sh my-story
```

| Setting | Meaning | Allowed |
|---|---|---|
| `title`, `tagline`, `place` | Text on the page | any text |
| `first`, `one`, `many` | What you call the people and the items | any text |
| `coming`, `stuck`, `button` | Small labels | any text |
| `items` | Example items, used in turn | a list of names |
| `rush` | Items in one rush | 1 to 5000 |
| `double_every` | Every Nth item is sent twice. 0 means never | 0 to 5000 |
| `send_gap` | Seconds between new items | 0 to 5 |
| `work_seconds` | Seconds of work for one item | 0 to 5 |
| `per_worker` | Waiting items for each worker | 1 to 1000 |
| `max_workers` | Most workers at one time | 1 to 32 |
| `queue`, `table`, `bucket` | Names of the SQS queue, DynamoDB table and S3 bucket | 3 to 42 lowercase letters, digits or hyphens |

A mistake in the file stops the start with a message that names the setting.

Ready examples: `lunch`, `exam-form` and `tickets`. The ticket example shows the rush only. It does
not check whether seats are sold out.

## 2. Add your own logic (a little Python)

Edit `handle()` in [`app/handler.py`](../app/handler.py). It runs once for every item before it is
saved. The fields that you return are stored in DynamoDB with the item.

```python
def handle(item):
    return {"status": "accepted", "price": "120"}
```

Two rules keep your data safe:

- **Raise an error if something is wrong.** The item is not saved, and the queue gives it out again.
- **Expect the same item twice.** The database refuses the copy, but `handle()` has already run again.

An item that always fails is retried for ever. There is no dead-letter queue yet.

## 3. Change the design

The AWS-style calls are in `app/server.py`: `sqs()`, `ddb()` and `call()` for S3. Floci supports many
more services, see [its documentation](https://github.com/floci-io/floci). After any change, run a rush,
kill Floci, restart it and count. If "Lost" is not 0, your change has a problem.

## What this template does not do

- It does not connect to a real AWS account. The address and the dummy credentials are fixed to
  this laptop on purpose.
- It does not use Azure or Google Cloud.
- It does not run on Kubernetes yet. The workers are threads in the app.
