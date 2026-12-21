"""Fixed trusted XML specimens to separate parsing, schema and query."""
from lxml import etree

# tag::schema[]
SCHEMA = b"""<xs:schema xmlns:xs="http://www.w3.org/2001/XMLSchema">
  <xs:element name="profile">
    <xs:complexType>
      <xs:sequence>
        <xs:element name="username" type="xs:string"/>
      </xs:sequence>
    </xs:complexType>
  </xs:element>
</xs:schema>"""
# end::schema[]

COMPLETE = b"<profile><username>alice</username></profile>"
INCOMPLETE = b"<profile/>"


# tag::xml-contracts[]
def xml_observation(document):
    # Only called on bounded, trusted, fixed specimens in this chapter.
    parser = etree.XMLParser(resolve_entities=False,
                             load_dtd=False, no_network=True)
    root = etree.fromstring(document, parser)
    schema = etree.XMLSchema(etree.fromstring(SCHEMA, parser))
    return schema.validate(root), root.xpath("./username/text()")
# end::xml-contracts[]


if __name__ == "__main__":
    for document in (COMPLETE, INCOMPLETE):
        print(document.decode(), xml_observation(document))
