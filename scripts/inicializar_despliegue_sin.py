"""Materialize the documented, verified corpus revision on the deployment server."""
import os
from contextlib import closing

from qdrant_client import QdrantClient

from rag_sin.dense import LAYOUT, DenseIndex
from rag_sin.index import published_collection
from scripts.cerrar_corpus_sin import publish as publish_base
from scripts.publicar_cotejo_adicional_sin import (
    ALIAS,
    DATABASE,
    copy_base,
    points,
    publish,
)

REVISION = "sin_judicial_fc6504b8a67a5cc9311bce2c"


def main():
    with closing(QdrantClient(url=os.environ["SIN_QDRANT_URL"], timeout=120)) as database:
        if (published_collection(database, ALIAS) == REVISION
                and database.collection_exists(REVISION)
                and database.count(REVISION, exact=True).count == 5022
                and DenseIndex.is_prepared(database, REVISION)):
            passage_ids = {p.id for p in points(database, REVISION)
                           if p.payload.get("tipo_registro") != "documento"}
            dense_ids = {p.id for p in points(database, f"{REVISION}_{LAYOUT}_listo")}
            if len(passage_ids) == 4961 and passage_ids == dense_ids:
                print(f"Revision available: {REVISION}")
                return
            raise RuntimeError("Published revision and dense index differ")
        publish_base()
        with closing(QdrantClient(path=str(DATABASE))) as source:
            copy_base(source, database)
        result = publish(database)
        if published_collection(database, ALIAS) != REVISION or result["pasajes"] != 4961:
            raise RuntimeError("Unexpected published revision")
        print(result)


if __name__ == "__main__":
    main()
