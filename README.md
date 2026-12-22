# You Don't Know JSON: example code

<img src="cover.jpg" alt="Cover of You Don't Know JSON, Second Edition, by Dayna Blackwell: five pairs of nested curly braces around a black dot" width="300">

Example code for the book *You Don't Know JSON* by Dayna Blackwell.

| Directory | Edition |
| --- | --- |
| [`examples/`](examples) | Second edition, in preparation |
| [`first-edition/`](first-edition) | First edition, kept as it was published |

If your book names a directory such as `chapter-03-json-schema`, you have the first edition.

## Second edition

The files share one directory because many of them import each other.
They run on a single computer with made-up data.
Most show one decision from the book in a small program, and leave out what a production service would need, such as TLS, real accounts and monitoring.

| Chapter | Files to start with |
| --- | --- |
| 1 | `duplicate_names.py`, `representation.py`, `representation.mjs`, `stringify.mjs`, `absent.go`, `socialdev.py` |
| 2 | `compatibility.py`, `profile_adapter.py`, `count_failures.sh` |
| 3 | `schema_validation.py`, `schema_composition.py`, `schema_references.py`, `schema_evolution.py`, `schema_kinds.py`, `bio_ajv.mjs` |
| 4 | `storage_sqlite.py`, `storage_postgres.sql`, `storage_mongodb.js`, `bio_postgres.mjs`, `bson_layout.py` |
| 5 | `wire_formats.py`, `wire_generated_checks.py`, `wire_profile.proto`, `wire_evolution.proto`, `profile_msgpack.mjs` |
| 6 | `rpc_protocol.py`, `rpc_client.py`, `rpc_transports.py`, `rpc_serve.py`, `rpc_server.mjs`, `rpc_batch.mjs`, `rpc_socket.mjs` |
| 7 | `jsonl_simple.py`, `jsonl_readline.mjs`, `count_failures.go`, `jsonl_records.py`, `jsonl_filter.py`, `jsonl_window.py`, `jsonl_checkpoint.py`, `jsonl_stream.mjs`, `jsonl_response.mjs` |
| 8 | `security_tokens.py`, `security_refresh.py`, `security_admission.py`, `webhook_signature.py`, `forged_tokens.mjs`, `verify_jose.mjs`, `webhook.mjs`, `merge.mjs`, `token_demo.py`, `jwe_demo.py`, `pkce.py` |
| 9 | `architecture_audit.py`, `xml_contracts.py` |
| 10 | `config_formats.py`, `config_lifecycle.py`, `config_migrate.py`, `yaml_two_ways.py`, `yaml_two_ways.mjs`, `merge_settings.mjs` |
| 11 | `api_server.py`, `api_state.py`, `api_pages.py`, `api_negotiation.py`, `bio_server.py`, `bio_client.mjs`, `page_client.mjs`, `api_conversation.py` |
| 12 | `pipeline_demo.py`, `pipeline_store.py`, `pipeline_event.py`, `pipeline_time.py`, `pipeline_extract.py`, `view_consumer.py`, `change_demo.py` |
| 13 | `test_event_versions.py`, `test_bad_events.py`, `contract_provider.py`, `contract_verify.py`, `profile_client.mjs`, `load_profile.js`, `views_test.go` |
| 14 | `future_evolution.py`, `archive_migrate.py` |
| Appendix A | `reference_rules.py` |

## Run the Python tests

You need Python 3.12.
Some tests also call Node.js 22, jq or Bash, and Python skips them if the tool is missing.
The last line of the output says how many were skipped.

```sh
cd examples
python3.12 -m venv .venv
. .venv/bin/activate
for file in requirements-*.txt; do python -m pip install -r "$file"; done
python -m unittest
```

Appendix B of the book lists the packages for each chapter, if you want to install fewer.

## Run the JavaScript tests

You need Node.js 22. The tests need no packages.

```sh
cd examples
node --test
```

A few programs need a package. Install the fixed versions first:

```sh
npm ci
node bio_ajv.mjs
```

## Run the generated Protobuf example

After the Python setup above:

```sh
python -m pip install grpcio-tools==1.76.0
python -m grpc_tools.protoc -I. --python_out=. wire_profile.proto wire_evolution.proto
python wire_generated_checks.py
```

## Run the database examples

Use servers that you can afford to lose.
The PostgreSQL file rolls back its changes, and the MongoDB file drops the collection that it creates.

```sh
psql -X -v ON_ERROR_STOP=1 -f storage_postgres.sql   # PostgreSQL 18
mongosh --file storage_mongodb.js                    # MongoDB 8.0
```

The program `bio_postgres.mjs` needs `npm ci` first, and reads the address and password of a PostgreSQL server from `PGHOST`, `PGPORT`, `PGUSER` and `PGPASSWORD`.

## Run the Kafka and load test examples

Chapter 12 gives the commands for `send_views.py` and `view_consumer.py`, which need Docker and `requirements-kafka.txt`.
Chapter 13 gives those for `load_profile.js`, which needs [k6](https://k6.io), and for `views_test.go`, which needs Go and an empty directory of its own.

`wire_cbor_native_check.py` is optional and needs the libcbor 0.10 shared library on Linux.

## Problems

Please [open an issue](https://github.com/blackwell-systems/you-dont-know-json/issues) and say which edition you have.

## License

The code in this repository is available under the [MIT License](LICENSE).
The license covers the code only. It does not cover the text of the book or its cover image, which are copyright Dayna Blackwell.
