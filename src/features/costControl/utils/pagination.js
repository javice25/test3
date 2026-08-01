export const COST_CONTROL_DEFAULT_PAGE_SIZE = 50;
export const COST_CONTROL_MAX_PAGE_SIZE = 100;

function finiteInteger(value, fallback) {
  const parsed = Number(value);
  return Number.isFinite(parsed) ? Math.trunc(parsed) : fallback;
}

function positiveInteger(value, fallback) {
  return Math.max(1, finiteInteger(value, fallback));
}

export function paginationResults(payload) {
  if (Array.isArray(payload)) return payload;
  return Array.isArray(payload?.results) ? payload.results : [];
}

export function normalizePagination(payload, requestedPage = 1) {
  const results = paginationResults(payload);
  const fallbackPageSize = results.length || COST_CONTROL_DEFAULT_PAGE_SIZE;
  const count = Math.max(0, finiteInteger(payload?.count, results.length));
  const pageSize = positiveInteger(payload?.page_size, fallbackPageSize);
  const totalPages = positiveInteger(
    payload?.total_pages,
    Math.ceil(count / pageSize) || 1,
  );
  const page = Math.min(
    totalPages,
    positiveInteger(payload?.page, requestedPage),
  );

  return {
    results,
    count,
    page,
    pageSize,
    totalPages,
    next: payload?.next ?? (page < totalPages ? page + 1 : null),
    previous: payload?.previous ?? (page > 1 ? page - 1 : null),
  };
}

export const normalizePage = normalizePagination;

function nextPageNumber(page) {
  if (Number.isInteger(page.next) && page.next > page.page) {
    return page.next;
  }
  if (page.next && page.page < page.totalPages) return page.page + 1;
  if (page.next === null || page.next === undefined) {
    return page.page < page.totalPages ? page.page + 1 : null;
  }
  return null;
}

export async function fetchAllPages(
  fetchPage,
  filters = {},
  { pageSize = COST_CONTROL_MAX_PAGE_SIZE, maxPages = 10000 } = {},
) {
  if (typeof fetchPage !== "function") {
    throw new TypeError("fetchPage must be a function.");
  }

  const requestedPageSize = Math.min(
    COST_CONTROL_MAX_PAGE_SIZE,
    positiveInteger(pageSize, COST_CONTROL_MAX_PAGE_SIZE),
  );
  const pageLimit = positiveInteger(maxPages, 10000);
  const allResults = [];
  const visited = new Set();
  let pageNumber = 1;

  while (pageNumber !== null) {
    if (visited.has(pageNumber) || visited.size >= pageLimit) {
      throw new Error("Cost-control pagination did not terminate safely.");
    }
    visited.add(pageNumber);

    const payload = await fetchPage({
      ...filters,
      page: pageNumber,
      page_size: requestedPageSize,
    });
    const page = normalizePagination(payload, pageNumber);
    allResults.push(...page.results);
    pageNumber = nextPageNumber(page);
  }

  return allResults;
}

export async function fetchPageCount(fetchPage, filters = {}) {
  if (typeof fetchPage !== "function") {
    throw new TypeError("fetchPage must be a function.");
  }
  const payload = await fetchPage({ ...filters, page: 1, page_size: 1 });
  return normalizePagination(payload, 1).count;
}

export const fetchAllPaginatedResults = fetchAllPages;
export const countPaginatedResults = fetchPageCount;
