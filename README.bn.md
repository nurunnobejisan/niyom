# Niyom (নিয়ম)

বাংলাদেশ ব্যাংক ও বিএফআইইউ সার্কুলারের সময়-ভিত্তিক open knowledge graph।

## ব্যবহার

```bash
pip install -e ".[dev]"
niyom update
niyom search "loan rescheduling" --as-of 2025-06-30
```

### MCP সার্ভার

`niyom-mcp --db data/niyom.db` দিয়ে Claude Desktop বা Cursor-এ সার্কুলার
গ্রাফ ব্যবহার করুন। পাঁচটি টুল: `search_circulars`, `get_circular`,
`amendment_chain`, `rules_as_of`, `whats_new`। প্রতিটি ফলাফলে ডিসক্লেইমার ও
মূল উৎসের লিংক থাকে। বিস্তারিত: [docs/mcp.md](docs/mcp.md)।

এটি আইনি বা কমপ্লায়েন্স পরামর্শ নয়। retrieval নির্ভুলতা **এখনো মাপা হয়নি**।
