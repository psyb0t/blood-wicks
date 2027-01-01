import React, { useEffect, useState } from "react";
import Layout from "@theme/Layout";
import Link from "@docusaurus/Link";
import useBaseUrl from "@docusaurus/useBaseUrl";

const description = "Search the blood-wicks docs for indicators, the API, the command line and errors.";

export default function Search() {
  const indexUrl = useBaseUrl("/search-data.json");
  const [query, setQuery] = useState("");
  const [pages, setPages] = useState(null);
  const [hasError, setHasError] = useState(false);

  useEffect(() => {
    const controller = new AbortController();
    fetch(indexUrl, { signal: controller.signal })
      .then((response) => {
        if (!response.ok) throw new Error("Search index unavailable");
        return response.json();
      })
      .then(setPages)
      .catch(() => {
        if (!controller.signal.aborted) setHasError(true);
      });
    return () => controller.abort();
  }, [indexUrl]);

  const terms = query.toLowerCase().trim().split(/\s+/).filter(Boolean);
  const results = terms.length === 0 ? [] : (pages ?? []).filter((page) => {
    const text = `${page.title} ${page.description} ${page.text}`.toLowerCase();
    return terms.every((term) => text.includes(term));
  });

  return (
    <Layout title="Search" description={description}>
      <main className="container margin-vert--lg">
        <h1>Search</h1>
        <label htmlFor="search-query">Search the documentation</label>
        <input
          id="search-query"
          className="navbar__search-input margin-vert--sm"
          type="search"
          value={query}
          onChange={(event) => setQuery(event.target.value)}
        />
        <p role="status">
          {hasError ? "The search index is unavailable." : pages === null
            ? "Loading the search index."
            : terms.length > 0 ? `${results.length} results` : ""}
        </p>
        <ul>
          {results.map((page) => (
            <li key={page.path}>
              <Link to={page.path}>{page.title}</Link>
              <p>{page.description}</p>
            </li>
          ))}
        </ul>
      </main>
    </Layout>
  );
}
