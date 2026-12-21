package views

import (
	"encoding/json"
	"testing"
)

func FuzzViews(f *testing.F) {
	f.Add([]byte(`{"views":2}`))
	f.Fuzz(func(t *testing.T, raw []byte) {
		var event struct {
			Views int `json:"views"`
		}
		if json.Unmarshal(raw, &event) != nil || event.Views == 0 {
			return
		}
		var members map[string]any
		if json.Unmarshal(raw, &members) != nil {
			t.Fatal("the second decoder refused the text")
		}
		if _, ok := members["views"]; !ok {
			t.Errorf("%d views, but no member named views", event.Views)
		}
	})
}
