// Count the failed requests in JSON Lines from standard input.

// tag::count[]
package main

import (
	"bufio"
	"encoding/json"
	"fmt"
	"log"
	"os"
)

func main() {
	lines := bufio.NewScanner(os.Stdin)
	lines.Buffer(nil, 1024*1024)
	failures := 0
	for lines.Scan() {
		var event struct {
			Status int `json:"status"`
		}
		if err := json.Unmarshal(lines.Bytes(), &event); err != nil {
			log.Fatal(err)
		}
		if event.Status >= 400 {
			failures++
		}
	}
	if err := lines.Err(); err != nil {
		log.Fatal(err)
	}
	fmt.Println(failures)
}

// end::count[]
