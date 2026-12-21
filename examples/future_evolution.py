"""Selected local schema-resolution and relay experiments."""
from copy import deepcopy
from io import BytesIO

from fastavro import schemaless_reader, schemaless_writer
from google.protobuf import descriptor_pb2, descriptor_pool, json_format
from google.protobuf import message_factory


# tag::schemas[]
AVRO_V1 = {"type": "record", "name": "View", "namespace": "socialdev",
           "fields": [{"name": "id", "type": "string"},
                      {"name": "views", "type": "int"}]}
AVRO_V2 = deepcopy(AVRO_V1)
AVRO_V2["fields"].append({"name": "source", "type": "string",
                          "default": "socialdev"})
# end::schemas[]


# tag::avro-resolution[]
def resolve_avro(writer_schema, reader_schema, value):
    out = BytesIO()
    schemaless_writer(out, writer_schema, value)
    payload = out.getvalue()
    result = schemaless_reader(BytesIO(payload), writer_schema,
                               reader_schema)
    return payload, result
# end::avro-resolution[]


# tag::proto-class[]
def proto_class(version):
    file = descriptor_pb2.FileDescriptorProto()
    file.name = f"view_v{version}.proto"
    file.package = "socialdev"
    file.syntax = "proto3"
    message = file.message_type.add()
    message.name = "View"
    types = descriptor_pb2.FieldDescriptorProto
    for name, number, kind in [("id", 1, types.TYPE_STRING),
                               ("views", 2, types.TYPE_INT64)]:
        field = message.field.add()
        field.name, field.number, field.type = name, number, kind
        field.label = descriptor_pb2.FieldDescriptorProto.LABEL_OPTIONAL
    if version == 2:
        field = message.field.add()
        field.name, field.number = "source", 3
        field.type = types.TYPE_STRING
        field.label = descriptor_pb2.FieldDescriptorProto.LABEL_OPTIONAL
    pool = descriptor_pool.DescriptorPool()
    pool.Add(file)
    return message_factory.GetMessageClass(
        pool.FindMessageTypeByName("socialdev.View"))
# end::proto-class[]


# tag::proto-relay[]
def relay_observations():
    old, new = proto_class(1), proto_class(2)
    written = new(id="e1", views=2, source="socialdev")
    older = old.FromString(written.SerializeToString())
    binary = new.FromString(older.SerializeToString())
    old_json = json_format.MessageToJson(older)
    rebuilt = old()
    json_format.Parse(old_json, rebuilt)
    through_json = new.FromString(rebuilt.SerializeToString())
    return binary.source, through_json.source
# end::proto-relay[]


if __name__ == "__main__":
    # tag::avro-run[]
    raw, result = resolve_avro(AVRO_V1, AVRO_V2,
                               {"id": "e1", "views": 2})
    print(raw.hex(" "), result)
    raw, result = resolve_avro(AVRO_V2, AVRO_V1,
                               {"id": "e1", "views": 2,
                                "source": "web"})
    print(raw.hex(" "), result)
    print(schemaless_reader(BytesIO(raw), AVRO_V1))
    # end::avro-run[]
    print("through binary, then JSON:", relay_observations())
    old = proto_class(1)(id="e1", views=2)
    print(json_format.MessageToJson(old))
