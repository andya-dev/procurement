package config

import (
	"bufio"
	"os"
	"path/filepath"
	"strconv"
	"strings"
)

type Settings struct {
	ArchitectureOption       string
	ServiceName              string
	RuleVersion              string
	PromptVersion            string
	DatabaseURL              string
	RedisURL                 string
	RedisPrefix              string
	QdrantURL                string
	QdrantCollection         string
	QdrantSemanticThreshold  float64
	GeminiAPIKey             string
	GeminiModel              string
	GeminiTier2Model         string
	GeminiEmbedModel         string
	GeminiBaseURL            string
	OllamaBaseURL            string
	OllamaChatModel          string
	OllamaEmbedModel         string
	CascadeConfidenceThresh  float64
	Port                     int
	CacheTTLSeconds          int
	IdempotencyTTLSeconds    int
	SingleflightLockMS       int
	LLMTimeoutSeconds        int
	OllamaTimeoutSeconds     int
	CBFailureThreshold       int64
	CBResetSeconds           int
}

func loadDotEnvIfPresent() {
	candidates := []string{
		filepath.Join("..", "..", ".env"),
		filepath.Join("..", "..", "infra", ".env"),
		filepath.Join("..", "infra", ".env"),
		filepath.Join("infra", ".env"),
		".env",
	}
	for _, p := range candidates {
		f, err := os.Open(p)
		if err != nil {
			continue
		}
		scanner := bufio.NewScanner(f)
		for scanner.Scan() {
			line := strings.TrimSpace(scanner.Text())
			if line == "" || strings.HasPrefix(line, "#") {
				continue
			}
			parts := strings.SplitN(line, "=", 2)
			if len(parts) != 2 {
				continue
			}
			k := strings.TrimSpace(parts[0])
			v := strings.Trim(strings.TrimSpace(parts[1]), `"'`)
			if os.Getenv(k) == "" {
				_ = os.Setenv(k, v)
			}
		}
		_ = f.Close()
		break
	}
}

func envStr(key, def string) string {
	if v := os.Getenv(key); v != "" {
		return v
	}
	return def
}

func envInt(key string, def int) int {
	if v := os.Getenv(key); v != "" {
		if n, err := strconv.Atoi(v); err == nil {
			return n
		}
	}
	return def
}

func envFloat(key string, def float64) float64 {
	if v := os.Getenv(key); v != "" {
		if f, err := strconv.ParseFloat(v, 64); err == nil {
			return f
		}
	}
	return def
}

func Load() Settings {
	loadDotEnvIfPresent()
	return Settings{
		ArchitectureOption:      "C",
		ServiceName:             "buyamia-lfl-option-c-go",
		RuleVersion:             "units-v1.3.0-go",
		PromptVersion:           "semantic-judge-v1.2.0",
		DatabaseURL:             envStr("DATABASE_URL", "postgresql://buyamia:buyamia2026@127.0.0.1:5434/buyamia_lfl"),
		RedisURL:                envStr("REDIS_URL", "redis://127.0.0.1:6379/0"),
		RedisPrefix:             "lfl:c",
		QdrantURL:               envStr("QDRANT_URL", "http://127.0.0.1:6333"),
		QdrantCollection:        "lfl_c_l2_cloud",
		QdrantSemanticThreshold: envFloat("QDRANT_SEMANTIC_THRESHOLD", 0.93),
		GeminiAPIKey:            envStr("GEMINI_API_KEY", ""),
		GeminiModel:             envStr("GEMINI_MODEL", "gemini-3.5-flash-lite"),
		GeminiTier2Model:        envStr("GEMINI_TIER2_MODEL", "gemini-3.5-flash"),
		GeminiEmbedModel:        envStr("GEMINI_EMBED_MODEL", "gemini-embedding-001"),
		GeminiBaseURL:           envStr("GEMINI_BASE_URL", "https://generativelanguage.googleapis.com/v1beta"),
		OllamaBaseURL:           envStr("OLLAMA_BASE_URL", "http://127.0.0.1:11434"),
		OllamaChatModel:         envStr("OLLAMA_CHAT_MODEL", "qwen2.5:7b"),
		OllamaEmbedModel:        envStr("OLLAMA_EMBED_MODEL", "nomic-embed-text:latest"),
		CascadeConfidenceThresh: envFloat("CASCADE_OLLAMA_CONFIDENCE_THRESHOLD", 0.85),
		Port:                    envInt("OPTION_C_PORT", 8003),
		CacheTTLSeconds:         envInt("CACHE_TTL_SECONDS", 604800),
		IdempotencyTTLSeconds:   envInt("IDEMPOTENCY_TTL_SECONDS", 86400),
		SingleflightLockMS:      envInt("SINGLEFLIGHT_LOCK_MS", 15000),
		LLMTimeoutSeconds:       envInt("LLM_TIMEOUT_SECONDS", 12),
		OllamaTimeoutSeconds:    envInt("OLLAMA_CASCADE_TIMEOUT_SECONDS", 12),
		CBFailureThreshold:      int64(envInt("CIRCUIT_BREAKER_FAILURE_THRESHOLD", 5)),
		CBResetSeconds:          envInt("CIRCUIT_BREAKER_RESET_SECONDS", 30),
	}
}
