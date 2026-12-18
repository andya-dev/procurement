package domain

import "testing"

func TestSanitizeSingleQuestionEnforcesStrictSingleQuestion(t *testing.T) {
	if SanitizeSingleQuestion(nil) != nil {
		t.Fatal("expected nil for nil input")
	}
	empty := "   "
	if SanitizeSingleQuestion(&empty) != nil {
		t.Fatal("expected nil for blank input")
	}
	multi := "How many ml per carton? And what is the brand?"
	got := SanitizeSingleQuestion(&multi)
	if got == nil || *got != "How many ml per carton?" {
		t.Fatalf("expected strictly first question, got %v", got)
	}
	noQ := "Confirm exact pack size"
	got2 := SanitizeSingleQuestion(&noQ)
	if got2 == nil || *got2 != "Confirm exact pack size?" {
		t.Fatalf("expected trailing question mark, got %v", got2)
	}
}

func TestStrPtrHelper(t *testing.T) {
	p := StrPtr("buyamia")
	if p == nil || *p != "buyamia" {
		t.Fatalf("unexpected StrPtr result: %v", p)
	}
}
