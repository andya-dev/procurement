package infra

import (
	"testing"
)

func fnv1aBucket(tok string) uint32 {
	var h uint32 = 2166136261
	for i := 0; i < len(tok); i++ {
		h ^= uint32(tok[i])
		h *= 16777619
	}
	return h % sparseBuckets
}

func TestBuildQdrantCollectionSchema(t *testing.T) {
	schema := BuildQdrantCollectionSchema()

	vecs, ok := schema["vectors"].(map[string]any)
	if !ok {
		t.Fatalf("expected named vectors map")
	}
	td, ok := vecs["text_dense"].(map[string]any)
	if !ok || td["size"] != 768 || td["distance"] != "Cosine" {
		t.Fatalf("unexpected text_dense config: %+v", td)
	}
	img, ok := vecs["image_dense"].(map[string]any)
	if !ok || img["size"] != 512 || img["on_disk"] != true {
		t.Fatalf("unexpected image_dense config: %+v", img)
	}

	sparse, ok := schema["sparse_vectors"].(map[string]any)
	if !ok {
		t.Fatalf("expected sparse_vectors map")
	}
	lex, ok := sparse["lexical_sparse"].(map[string]any)
	if !ok || lex["modifier"] != "idf" {
		t.Fatalf("unexpected lexical_sparse config: %+v", lex)
	}

	hnsw, ok := schema["hnsw_config"].(map[string]any)
	if !ok || hnsw["m"] != 16 || hnsw["payload_m"] != 16 {
		t.Fatalf("unexpected hnsw_config: %+v", hnsw)
	}

	quant, ok := schema["quantization_config"].(map[string]any)
	if !ok {
		t.Fatalf("expected quantization_config")
	}
	scalar, ok := quant["scalar"].(map[string]any)
	if !ok || scalar["type"] != "int8" || scalar["always_ram"] != true {
		t.Fatalf("unexpected scalar quantization config: %+v", scalar)
	}
}

func TestBuildLexicalSparseDeterminismAndParity(t *testing.T) {
	sp := BuildLexicalSparse("Greenfields UHT Milk 1L || greenfields fresh uht")
	if len(sp.Indices) != len(sp.Values) || len(sp.Indices) == 0 {
		t.Fatalf("expected non-empty aligned sparse vector, got %+v", sp)
	}
	for i := 1; i < len(sp.Indices); i++ {
		if sp.Indices[i] <= sp.Indices[i-1] {
			t.Fatalf("expected strictly sorted indices, got %+v", sp.Indices)
		}
	}
	counts := map[uint32]float64{}
	for i, idx := range sp.Indices {
		counts[idx] = sp.Values[i]
	}
	if counts[fnv1aBucket("greenfields")] != 2.0 {
		t.Fatalf("expected greenfields TF=2.0, got %v", counts[fnv1aBucket("greenfields")])
	}
	if counts[fnv1aBucket("uht")] != 2.0 {
		t.Fatalf("expected uht TF=2.0, got %v", counts[fnv1aBucket("uht")])
	}
	if empty := BuildLexicalSparse("a b c"); len(empty.Indices) != 0 {
		t.Fatalf("expected single-char tokens to be ignored, got %+v", empty)
	}
}

func TestNormalizeTenantDefault(t *testing.T) {
	if got := normalizeTenant("   "); got != DefaultTenantID {
		t.Fatalf("expected %s, got %s", DefaultTenantID, got)
	}
	if got := normalizeTenant("COMP-BALI-HORIZON"); got != "COMP-BALI-HORIZON" {
		t.Fatalf("expected COMP-BALI-HORIZON, got %s", got)
	}
}
