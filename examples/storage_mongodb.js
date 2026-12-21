// MongoDB 8.0 fixture; run with mongosh on a disposable server.
// Creates a uniquely named collection in a dedicated development DB,
// then drops only that collection. Requires an actual MongoDB server.
// tag::setup[]
const demo = db.getSiblingDB("ydkj_storage_fixture");
const name = "profiles_" + new ObjectId().toHexString();
const collection = demo.getCollection(name);

function ids(filter) {
  return collection.find(filter, { _id: 1 })
    .sort({ _id: 1 }).toArray().map(x => x._id).join(",");
}
// end::setup[]

function check(condition, message) {
  if (!condition) throw new Error(message);
}

try {
  // tag::validator[]
  demo.createCollection(name, {
    validator: {
      $jsonSchema: {
        bsonType: "object",
        required: ["_id", "username", "revision", "created"],
        properties: {
          _id: { bsonType: "string" },
          username: { bsonType: "string" },
          revision: { bsonType: "int" },
          created: { bsonType: "date" },
          bio: { bsonType: ["null", "string"] }
        }
      }
    }
  });
  // end::validator[]
  // tag::load[]
  collection.insertMany([
    { _id: "user-a", username: "alice", revision: NumberInt(0),
      created: ISODate("2026-01-01T00:00:00Z"), bio: null,
      skills: ["Go"], ratings: [{ skill: "Go", level: 2 },
                              { skill: "Rust", level: 5 }] },
    { _id: "user-b", username: "bob", revision: NumberInt(0),
      created: ISODate("2026-01-02T00:00:00Z"),
      skills: ["Python"] },
    { _id: "user-c", username: "carol", revision: NumberInt(0),
      created: ISODate("2026-01-03T00:00:00Z"), bio: "Hi",
      skills: ["Go", "Python"], ratings: [{ skill: "Go", level: 5 }] }
  ]);
  // end::load[]

  // tag::indexes[]
  collection.createIndex({ username: 1 }, { unique: true });
  collection.createIndex({ skills: 1 });
  collection.createIndex({ created: 1 });
  // end::indexes[]

  // tag::query[]
  print(ids({ bio: null }));
  print(ids({ bio: { $exists: false } }));
  print(ids({ bio: { $type: "null" } }));
  print(ids({ skills: "Go" }));
  // end::query[]
  check(ids({ bio: null }) === "user-a,user-b", "null or missing");
  check(ids({ bio: { $exists: false } }) === "user-b", "missing");
  check(ids({ bio: { $type: "null" } }) === "user-a", "explicit null");
  check(ids({ skills: "Go" }) === "user-a,user-c", "skills match");

  // tag::public[]
  printjson(collection.findOne(
    { _id: "user-c" }, { username: 1, bio: 1, skills: 1 }));
  // end::public[]

  // tag::same-element[]
  print(ids({ "ratings.skill": "Go", "ratings.level": { $gte: 4 } }));
  print(ids({ ratings: {
    $elemMatch: { skill: "Go", level: { $gte: 4 } }
  } }));
  // end::same-element[]
  check(ids({ "ratings.skill": "Go", "ratings.level": { $gte: 4 } })
        === "user-a,user-c", "separate array elements");
  check(ids({ ratings: { $elemMatch: {
    skill: "Go", level: { $gte: 4 }
  } } }) === "user-c", "same element");

  // tag::update[]
  const first = collection.updateOne(
    { _id: "user-a", revision: NumberInt(0) },
    { $set: { bio: "New" }, $inc: { revision: NumberInt(1) } }
  );
  const stale = collection.updateOne(
    { _id: "user-a", revision: NumberInt(0) },
    { $set: { bio: "Stale" }, $inc: { revision: NumberInt(1) } }
  );
  print(first.matchedCount, stale.matchedCount);
  // end::update[]
  check(first.matchedCount === 1 && stale.matchedCount === 0,
        "revision conflict");
  check(collection.findOne({ _id: "user-a" }).bio === "New",
        "stale write");
  check(ids({ username: { $ne: null } }) === "user-a,user-b,user-c",
        "operator in place of a string");
  let rejected = false;
  try {
    collection.updateOne({ _id: "user-a" }, { $set: { bio: 3 } });
  } catch (error) {
    if (error.code !== 121) throw error;
    rejected = true;
  }
  check(rejected, "validator rejection");
  print("MongoDB checks passed");
} finally {
  collection.drop();
}
