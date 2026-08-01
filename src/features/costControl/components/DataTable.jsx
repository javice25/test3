function cellValue(row, column) {
  if (column.render) return column.render(row);
  if (column.accessor) return column.accessor(row);
  return row?.[column.key] ?? "—";
}

export function DataTable({
  columns = [],
  rows = [],
  getRowKey = (row) => row.id,
  caption,
  ariaLabel,
  children,
  className = "",
}) {
  return (
    <div className={`cost-control-table-wrap ${className}`.trim()}>
      <table className="cost-control-table" aria-label={ariaLabel}>
        {caption && <caption>{caption}</caption>}
        {children || (
          <>
            <thead>
              <tr>
                {columns.map((column) => (
                  <th
                    key={column.key}
                    scope="col"
                    className={column.className}
                  >
                    {column.label}
                  </th>
                ))}
              </tr>
            </thead>
            <tbody>
              {rows.map((row, index) => (
                <tr key={getRowKey(row, index)}>
                  {columns.map((column, columnIndex) => {
                    const Cell = columnIndex === 0 ? "th" : "td";
                    return (
                      <Cell
                        key={column.key}
                        scope={columnIndex === 0 ? "row" : undefined}
                        className={column.className}
                        data-label={column.label}
                      >
                        {cellValue(row, column)}
                      </Cell>
                    );
                  })}
                </tr>
              ))}
            </tbody>
          </>
        )}
      </table>
    </div>
  );
}
