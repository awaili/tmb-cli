CREATE PROCEDURE dbo.report @from DATE, @to DATE AS
BEGIN
  SET NOCOUNT ON;
  SELECT TOP 100 id, ISNULL(name, '') AS name, GETDATE() AS now
  INTO #tmp FROM orders WHERE created BETWEEN @from AND @to;
  SELECT * FROM #tmp;
  DROP TABLE #tmp;
END;
