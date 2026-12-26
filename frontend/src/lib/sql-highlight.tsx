"use client";

import React, { useState } from "react";
import { Check, Copy } from "lucide-react";
import { cn } from "./cn";

export type SqlTokenType =
  | "keyword"
  | "function"
  | "string"
  | "number"
  | "comment"
  | "param"
  | "operator"
  | "punctuation"
  | "identifier"
  | "whitespace";

export interface SqlToken {
  type: SqlTokenType;
  value: string;
}

const SQL_KEYWORDS = new Set([
  "SELECT",
  "FROM",
  "WHERE",
  "AND",
  "OR",
  "NOT",
  "IN",
  "IS",
  "NULL",
  "AS",
  "ON",
  "JOIN",
  "INNER",
  "LEFT",
  "RIGHT",
  "FULL",
  "OUTER",
  "CROSS",
  "GROUP",
  "BY",
  "ORDER",
  "ASC",
  "DESC",
  "HAVING",
  "LIMIT",
  "OFFSET",
  "DISTINCT",
  "ALL",
  "UNION",
  "INTERSECT",
  "EXCEPT",
  "WITH",
  "RECURSIVE",
  "CASE",
  "WHEN",
  "THEN",
  "ELSE",
  "END",
  "BETWEEN",
  "LIKE",
  "ILIKE",
  "EXISTS",
  "CAST",
  "TRUE",
  "FALSE",
  "OVER",
  "PARTITION",
  "ROWS",
  "RANGE",
  "PRECEDING",
  "FOLLOWING",
  "UNBOUNDED",
  "CURRENT",
  "ROW",
  "INSERT",
  "INTO",
  "VALUES",
  "UPDATE",
  "SET",
  "DELETE",
  "DROP",
  "ALTER",
  "CREATE",
  "TABLE",
  "VIEW",
  "INDEX",
  "TRUNCATE",
  "PRAGMA",
  "ATTACH",
  "DETACH",
  "GRANT",
  "REVOKE",
  "EXPLAIN",
  "QUERY",
  "PLAN",
]);

const SQL_FUNCTIONS = new Set([
  "COUNT",
  "SUM",
  "AVG",
  "MIN",
  "MAX",
  "ROUND",
  "ABS",
  "COALESCE",
  "IFNULL",
  "NULLIF",
  "LOWER",
  "UPPER",
  "LENGTH",
  "TRIM",
  "SUBSTR",
  "SUBSTRING",
  "CONCAT",
  "DATE",
  "STRFTIME",
  "DATE_TRUNC",
  "EXTRACT",
  "YEAR",
  "MONTH",
  "DAY",
  "JULIANDAY",
  "LAG",
  "LEAD",
  "ROW_NUMBER",
  "RANK",
  "DENSE_RANK",
  "NTILE",
  "FIRST_VALUE",
  "LAST_VALUE",
  "PERCENT_RANK",
  "CUME_DIST",
  "POWER",
  "SQRT",
  "CEIL",
  "FLOOR",
  "MOD",
  "IFF",
]);

export function tokenizeSql(sql: string): SqlToken[] {
  const tokens: SqlToken[] = [];
  let i = 0;
  const len = sql.length;

  while (i < len) {
    const ch = sql[i];
    const next = sql[i + 1];

    // Whitespace
    if (/\s/.test(ch)) {
      let end = i + 1;
      while (end < len && /\s/.test(sql[end])) end++;
      tokens.push({ type: "whitespace", value: sql.slice(i, end) });
      i = end;
      continue;
    }

    // Line comment --
    if (ch === "-" && next === "-") {
      let end = i + 2;
      while (end < len && sql[end] !== "\n") end++;
      tokens.push({ type: "comment", value: sql.slice(i, end) });
      i = end;
      continue;
    }

    // Block comment /* ... */
    if (ch === "/" && next === "*") {
      let end = i + 2;
      while (end < len && !(sql[end] === "*" && sql[end + 1] === "/")) end++;
      end = Math.min(len, end + 2);
      tokens.push({ type: "comment", value: sql.slice(i, end) });
      i = end;
      continue;
    }

    // Single-quoted string
    if (ch === "'") {
      let end = i + 1;
      while (end < len) {
        if (sql[end] === "'" && sql[end + 1] === "'") {
          end += 2;
          continue;
        }
        if (sql[end] === "'") {
          end++;
          break;
        }
        end++;
      }
      tokens.push({ type: "string", value: sql.slice(i, end) });
      i = end;
      continue;
    }

    // Double-quoted or backtick identifier
    if (ch === '"' || ch === "`") {
      const quote = ch;
      let end = i + 1;
      while (end < len && sql[end] !== quote) end++;
      end = Math.min(len, end + 1);
      tokens.push({ type: "identifier", value: sql.slice(i, end) });
      i = end;
      continue;
    }

    // Named parameter :param or $1
    if (
      (ch === ":" && /[a-zA-Z_]/.test(next || "")) ||
      (ch === "$" && /[a-zA-Z0-9_]/.test(next || ""))
    ) {
      let end = i + 1;
      while (end < len && /[a-zA-Z0-9_]/.test(sql[end])) end++;
      tokens.push({ type: "param", value: sql.slice(i, end) });
      i = end;
      continue;
    }

    // Number
    if (/[0-9]/.test(ch)) {
      let end = i + 1;
      while (end < len && /[0-9._]/.test(sql[end])) end++;
      tokens.push({ type: "number", value: sql.slice(i, end) });
      i = end;
      continue;
    }

    // Identifier / keyword / function
    if (/[a-zA-Z_]/.test(ch)) {
      let end = i + 1;
      while (end < len && /[a-zA-Z0-9_$]/.test(sql[end])) end++;
      const word = sql.slice(i, end);
      const upper = word.toUpperCase();
      let peek = end;
      while (peek < len && sql[peek] === " ") peek++;
      if (SQL_FUNCTIONS.has(upper) && sql[peek] === "(") {
        tokens.push({ type: "function", value: word });
      } else if (SQL_KEYWORDS.has(upper)) {
        tokens.push({ type: "keyword", value: word });
      } else {
        tokens.push({ type: "identifier", value: word });
      }
      i = end;
      continue;
    }

    // Operators
    if (/[=<>!+\-*/%|&~]/.test(ch)) {
      let end = i + 1;
      if (end < len && /[=<>|]/.test(sql[end])) end++;
      tokens.push({ type: "operator", value: sql.slice(i, end) });
      i = end;
      continue;
    }

    // Punctuation
    tokens.push({ type: "punctuation", value: ch });
    i++;
  }

  return tokens;
}

const TOKEN_CLASS: Record<SqlTokenType, string> = {
  keyword: "text-[var(--sql-keyword)] font-semibold",
  function: "text-[var(--sql-fn)] font-medium",
  string: "text-[var(--sql-string)]",
  number: "text-[var(--sql-number)]",
  comment: "text-[var(--sql-comment)] italic",
  param: "text-[var(--sql-param)] font-medium",
  operator: "text-[var(--ink-muted)]",
  punctuation: "text-[var(--ink-muted)]",
  identifier: "text-[var(--ink)]",
  whitespace: "",
};

export interface SqlCodeBlockProps {
  code: string;
  label?: string;
  showLineNumbers?: boolean;
  className?: string;
  maxHeightClass?: string;
}

export function SqlCodeBlock({
  code,
  label,
  showLineNumbers = true,
  className,
  maxHeightClass = "max-h-[420px]",
}: SqlCodeBlockProps) {
  const [copied, setCopied] = useState(false);

  const lines = code.split("\n");

  const handleCopy = async () => {
    try {
      await navigator.clipboard.writeText(code);
      setCopied(true);
      window.setTimeout(() => setCopied(false), 1600);
    } catch {
      // Clipboard unavailable in restricted contexts
    }
  };

  return (
    <div
      className={cn(
        "overflow-hidden rounded-lg border border-[var(--border)] bg-[var(--surface-muted)]",
        className
      )}
    >
      <div className="flex items-center justify-between border-b border-[var(--border)] bg-[var(--surface)] px-3 py-1.5">
        <span className="font-mono text-xs font-medium text-[var(--ink-muted)]">
          {label || "SQL"}
        </span>
        <button
          type="button"
          onClick={handleCopy}
          aria-label={copied ? "SQL copied" : "Copy SQL"}
          className="inline-flex h-7 items-center gap-1.5 rounded-md border border-[var(--border)] bg-[var(--surface)] px-2 text-xs font-medium text-[var(--ink-muted)] transition-colors duration-150 hover:border-[var(--border-strong)] hover:text-[var(--ink)] focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[var(--accent)]"
        >
          {copied ? (
            <>
              <Check className="h-3.5 w-3.5 text-[var(--safe)]" />
              <span className="text-[var(--safe)]">Copied</span>
            </>
          ) : (
            <>
              <Copy className="h-3.5 w-3.5" />
              <span>Copy</span>
            </>
          )}
        </button>
      </div>
      <div className={cn("overflow-auto p-3", maxHeightClass)}>
        <pre className="font-mono text-[12.5px] leading-[1.65] tabular-nums">
          <code>
            {lines.map((line, lineIdx) => {
              const tokens = tokenizeSql(line);
              return (
                <div
                  key={lineIdx}
                  className="grid grid-cols-[auto_minmax(0,1fr)] gap-3"
                >
                  {showLineNumbers && (
                    <span
                      aria-hidden="true"
                      className="select-none text-right text-[var(--ink-muted)]/60"
                      style={{ minWidth: `${String(lines.length).length}ch` }}
                    >
                      {lineIdx + 1}
                    </span>
                  )}
                  <span className="whitespace-pre">
                    {tokens.length === 0
                      ? " "
                      : tokens.map((token, tokIdx) =>
                          token.type === "whitespace" ? (
                            <React.Fragment key={tokIdx}>
                              {token.value}
                            </React.Fragment>
                          ) : (
                            <span
                              key={tokIdx}
                              className={TOKEN_CLASS[token.type]}
                            >
                              {token.value}
                            </span>
                          )
                        )}
                  </span>
                </div>
              );
            })}
          </code>
        </pre>
      </div>
    </div>
  );
}
