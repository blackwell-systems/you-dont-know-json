// Three documents that a Go string cannot tell apart.

// tag::absent[]
package main

import (
	"encoding/json"
	"fmt"
)

func main() {
	for _, text := range []string{`{}`, `{"bio":null}`, `{"bio":""}`} {
		var plain struct{ Bio string }
		var pointer struct{ Bio *string }
		var raw struct{ Bio json.RawMessage }
		for _, target := range []any{&plain, &pointer, &raw} {
			if err := json.Unmarshal([]byte(text), target); err != nil {
				panic(err)
			}
		}
		fmt.Printf("%-13s %q %t %d\n",
			text, plain.Bio, pointer.Bio == nil, len(raw.Bio))
	}
}

// end::absent[]
