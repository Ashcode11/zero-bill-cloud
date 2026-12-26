"""Your business logic goes here.

The dashboard calls handle() once for every item, before it is saved.
Return a dictionary of extra text fields to store with the item in DynamoDB.

If handle() raises an error, the item is not saved. The queue gives it out again
after 8 seconds. After a crash the same item can also arrive twice, so avoid work
here that must not be repeated, such as charging a card.
"""


def handle(item):
    # item looks like {"id": "3f2a...", "item": "Biryani"}
    return {"status": "accepted"}
