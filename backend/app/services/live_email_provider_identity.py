
from pymongo import ASCENDING
from pymongo.write_concern import WriteConcern
from pymongo.read_preferences import ReadPreference

from app.services.live_email_dispatch import (
    COLLECTION_NAME,
    TEST_DATABASE_NAME,
)

from app.services.email_delivery_ledger import (
    ensure_test_database,
)


INDEX_NAME = "unique_live_provider_message_identity"

INDEX_KEYS = [
    ("provider_message_id", ASCENDING),
]

PARTIAL_FILTER = {
    "provider_message_id": {
        "$type": "string",
    },
}


class LiveProviderIdentityError(Exception):
    pass


def require(condition, message):

    if not condition:

        raise LiveProviderIdentityError(message)


def get_dispatch_collection(db):

    ensure_test_database(db)

    require(
        db.name == TEST_DATABASE_NAME,
        "Dedicated live test database required",
    )

    return db[COLLECTION_NAME].with_options(
        write_concern=WriteConcern(
            w="majority",
            j=True,
        ),
        read_preference=ReadPreference.PRIMARY,
    )


def verify_provider_identity_index(db):

    collection = get_dispatch_collection(db)

    indexes = collection.index_information()

    index = indexes.get(INDEX_NAME)

    require(
        isinstance(index, dict),
        "Provider identity index missing",
    )

    require(
        list(index.get("key", [])) == INDEX_KEYS,
        "Incorrect provider identity index keys",
    )

    require(
        index.get("unique") is True,
        "Provider identity index must be unique",
    )

    require(
        index.get("partialFilterExpression")
        == PARTIAL_FILTER,
        "Incorrect provider identity index filter",
    )

    require(
        index.get("sparse", False) is False,
        "Sparse provider identity index prohibited",
    )

    require(
        "expireAfterSeconds" not in index,
        "Expiring provider identity index prohibited",
    )

    require(
        index.get("collation", {}).get(
            "locale", "simple"
        ) == "simple",
        "Unexpected provider identity collation",
    )

    return True


def ensure_provider_identity_index(db):

    collection = get_dispatch_collection(db)

    indexes = collection.index_information()

    if INDEX_NAME not in indexes:

        collection.create_index(
            INDEX_KEYS,
            name=INDEX_NAME,
            unique=True,
            partialFilterExpression=PARTIAL_FILTER,
            collation={"locale": "simple"},
        )

    verify_provider_identity_index(db)

    return INDEX_NAME
