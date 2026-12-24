# Round 2 final submission checklist

Deadline: 27 December 2026, 11:59 PM IST.

## Demonstrate in the walkthrough
1. Start a Bengaluru vegetarian user with peanut allergy and ₹500 profile budget.
2. Ask for spicy food under ₹300 with 30-minute ETA and no peanuts.
3. Open the visible MCP tool trace. Explain actual search, menu, cart and preview.
4. Show the live cart and prove order history is empty before approval.
5. Say yes; show the order ID and simulated tracking.
6. Demonstrate dietary/allergy refusal and one multi-turn cart quantity update.
7. Raise the profile budget explicitly (e.g. ₹5,000) and build an eligible cart exceeding ₹2,000. Demonstrate the separate second yes.
8. Using MCP Inspector: connect with a fresh eval bearer token, list all tools, demonstrate invalid confirmation rejection and isolated cart.
9. Open the evaluation report and discuss a real failure without claiming perfect accuracy.

## Before submitting
- [ ] Generate a real Gemini API key in your provider dashboard and configure it as a hosting secret.
- [ ] Create PostgreSQL database and test all required flows against it.
- [ ] Create public GitHub repo and push source.
- [ ] Deploy HTTPS application and check /api/health returns 120 restaurants and 3000 dishes.
- [ ] Verify /mcp on a real external client using /api/eval/token.
- [ ] Run all 40 intents against deployed service; replace local-only metrics with actual deployment results.
- [ ] Run graphical browser smoke test, verify mobile layout, and fix issues.
- [ ] Confirm README and ARCHITECTURE.md match final deployment.
- [ ] Submit public repository URL and live URL before deadline.
