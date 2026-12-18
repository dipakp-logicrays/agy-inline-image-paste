# Inline Image Paste Rules

When a user prompt includes inline image tokens formatted as `[@/absolute/path/to/image.<ext>]`:

1. Treat each `[@/path/...]` token as an inline image placed at that exact position in the user's sentence.
2. Call `read_file` on each verified absolute path (stripping the surrounding `[@` and `]`) in left-to-right order before answering.
3. Deduplicate repeated references to the same path so `read_file` is called only once per unique file.
4. Never call `read_file` on paths marked missing; report missing paths clearly to the user instead.
