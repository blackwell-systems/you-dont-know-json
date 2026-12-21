// Show what each way of combining settings returns.
// tag::demo[]
import {defaults, file, overlay} from "./merge_settings.mjs";

const show = value => console.log(JSON.stringify(value));

show({...defaults, ...file});
show([0 || 8080, "" || "info", null ?? "local"]);
show([Boolean("false"), Number(""), Number(" 80 ")]);
show(overlay(defaults, file));
// end::demo[]
