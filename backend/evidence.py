def research_note(result, run):
    meta = result.get("data", {}).get("meta", {})
    provider = meta.get("provider", "unknown")
    n = run["overview"].get("n_trades")
    caution = "Low sample. Fewer than five trades. " if n is not None and n < 5 else ""
    return (f"Source {provider}. {meta.get('price_convention', 'Price adjustment unknown')}. "
            f"{caution}Selecting today's surviving companies can overstate returns. "
            "Check historical membership and out-of-sample results.")
