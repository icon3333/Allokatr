"use client";

import { Suspense, useState, useMemo, useCallback } from "react";
import { useRouter, useSearchParams } from "next/navigation";
import Link from "next/link";
import { useEnrich } from "@/hooks/use-enrich";
import { Alert, AlertDescription } from "@/components/ui/alert";
import { Skeleton } from "@/components/ui/skeleton";
import { PageHeader } from "@/components/shell/page-header";
import { SummaryBar } from "./summary-bar";
import { EnrichTable } from "./enrich-table";
import { BulkActionBar } from "./bulk-action-bar";
import { AddPositionDialog } from "./add-position-dialog";
import { CsvUploadDialog } from "./csv-upload-dialog";
import { PortfolioFooter } from "./portfolio-footer";

export default function EnrichPage() {
  return (
    <Suspense fallback={<EnrichSkeleton />}>
      <EnrichPageInner />
    </Suspense>
  );
}

function EnrichSkeleton() {
  return (
    <div className="space-y-4">
      <Skeleton className="h-8 w-32" />
      <Skeleton className="h-24 w-full" />
      <Skeleton className="h-96 w-full" />
    </div>
  );
}

function EnrichPageInner() {
  const enrich = useEnrich();
  const { refreshData } = enrich;
  const router = useRouter();
  const params = useSearchParams();
  const [showAddDialog, setShowAddDialog] = useState(params.get("action") === "add");
  const [showCsvDialog, setShowCsvDialog] = useState(params.get("action") === "import");
  const [manage, setManage] = useState(params.get("addPortfolio") === "1");
  const [createdName, setCreatedName] = useState("");
  const created = enrich.portfolioDropdown.find((p) => p.name === createdName);
  const portfolio = enrich.portfolioDropdown.find((p) => p.name === enrich.selectedPortfolio);
  const holdingsUrl = portfolio ? `/enrich?portfolio=${portfolio.id}` : "/enrich";
  const closeShortcut = () => {
    if (params.has("action")) router.replace(holdingsUrl, { scroll: false });
  };
  const handleCsvComplete = useCallback(async (handoffUrl: string, signal: AbortSignal) => {
    await refreshData();
    if (signal.aborted) return;
    router.replace(handoffUrl);
    setShowCsvDialog(false);
  }, [refreshData, router]);

  // Extract unique country options from data
  const countryOptions = useMemo(() => {
    const countries = new Set<string>();
    // Add from data
    for (const item of enrich.items) {
      if (item.effective_country && item.effective_country !== "N/A" && item.effective_country.trim()) {
        countries.add(item.effective_country);
      }
    }
    // Add common fallbacks
    for (const c of ["US", "DE", "GB", "FR", "CH", "NL", "JP", "CN", "CA", "AU", "IE", "KR", "SE", "IT", "ES"]) {
      countries.add(c);
    }
    return Array.from(countries).sort();
  }, [enrich.items]);

  const allSelected = enrich.sortedItems.length > 0 && enrich.sortedItems.every((i) => enrich.selectedIds.has(i.id));
  const someSelected = enrich.selectedIds.size > 0 && enrich.sortedItems.some((i) => enrich.selectedIds.has(i.id));

  const selectedManualNames = useMemo(() => {
    return enrich.items
      .filter((i) => enrich.selectedIds.has(i.id) && i.source === "manual")
      .map((i) => i.company);
  }, [enrich.items, enrich.selectedIds]);

  if (enrich.isLoading) {
    return (
      <div className="space-y-4">
        <PageHeader title="Holdings" />
        <Skeleton className="h-24 w-full" />
        <Skeleton className="h-96 w-full" />
      </div>
    );
  }

  if (enrich.error) {
    return (
      <div className="space-y-4">
        <PageHeader title="Holdings" />
        <Alert variant="destructive">
          <AlertDescription>{enrich.error}</AlertDescription>
        </Alert>
        <button className="underline" onClick={() => void refreshData()}>Retry</button>
      </div>
    );
  }

  return (
    <div className="space-y-4">
      <PageHeader title="Holdings" />
      {enrich.unvaluedOnly && <p className="text-sm" role="status">
        Showing positions without a valuation. Update prices or enter a manual value.{" "}
        <Link className="underline" href={holdingsUrl}>Show all positions</Link>
      </p>}

      <SummaryBar
        metrics={enrich.metrics}
        cashBalance={enrich.cashBalance}
        portfolioTotal={enrich.portfolioTotal}
        builderAvailable={enrich.builderAvailable}
        searchQuery={enrich.searchQuery}
        onSearchChange={(query) => { enrich.clearSelection(); enrich.setSearchQuery(query); }}
        selectedCount={enrich.selectedIds.size}
        isPriceUpdating={enrich.isPriceUpdating}
        onUpdateAll={enrich.updateAllPrices}
        onUpdateSelected={() => enrich.updateSelectedPrices(Array.from(enrich.selectedIds))}
        onAddPosition={() => setShowAddDialog(true)}
        onCsvUpload={() => setShowCsvDialog(true)}
        onDownloadCSV={enrich.downloadCSV}
        onSaveCash={enrich.saveCash}
      />

      <details open={manage || params.get("addPortfolio") === "1"} onToggle={(event) => setManage(event.currentTarget.open)}>
        <summary className="cursor-pointer text-sm">Manage portfolios</summary>
        <PortfolioFooter portfolioOptions={enrich.portfolioOptions} onManagePortfolio={async (action, values) => {
          const result = await enrich.managePortfolio(action, values);
          if (result.success && action === "add") setCreatedName(values.add_portfolio_name.toLowerCase());
          return result;
        }} />
      </details>
      {created && <p role="status" className="text-sm">
        {created.name} created. Assign positions in the table or{" "}
        <button className="underline" onClick={() => {
          router.replace(`/enrich?portfolio=${created.id}`);
          setCreatedName("");
        }}>open {created.name}</button>.{" "}
        <Link className="underline" href={`/plan?portfolio=${created.id}`}>Set targets</Link>
      </p>}

      {enrich.selectedIds.size > 0 && (
        <BulkActionBar
          selectedCount={enrich.selectedIds.size}
          selectedManualCount={enrich.selectedManualCount}
          selectedManualNames={selectedManualNames}
          portfolioOptions={enrich.portfolioOptions}
          countryOptions={countryOptions}
          onApply={(values) => enrich.applyBulkEdit(Array.from(enrich.selectedIds), values)}
          onDelete={() => enrich.deleteCompanies(Array.from(enrich.selectedIds))}
          onClear={enrich.clearSelection}
        />
      )}

      <EnrichTable
        items={enrich.sortedItems}
        sort={enrich.sort}
        columnHealth={enrich.columnHealth}
        selectedIds={enrich.selectedIds}
        portfolioOptions={enrich.portfolioOptions}
        countryOptions={countryOptions}
        allSelected={allSelected}
        someSelected={someSelected}
        onToggleSort={enrich.toggleSort}
        onToggleSelectAll={enrich.toggleSelectAll}
        onToggleSelect={enrich.toggleSelect}
        onSavePortfolio={enrich.savePortfolioChange}
        onSaveIdentifier={enrich.saveIdentifierChange}
        onSaveSector={enrich.saveSectorChange}
        onSaveThesis={enrich.saveThesisChange}
        onSaveCompany={enrich.saveCompanyChange}
        onSaveInvestmentType={enrich.saveInvestmentTypeChange}
        onSaveCountry={enrich.saveCountryChange}
        onSaveShares={enrich.saveSharesChange}
        onSaveTotalValue={enrich.saveTotalValueChange}
        onResetIdentifier={enrich.resetIdentifier}
        onResetCountry={enrich.resetCountry}
        onResetShares={enrich.resetShares}
        onResetCustomValue={enrich.resetCustomValue}
      />

      {enrich.sortedItems.length === 0 && !enrich.isLoading && (
        <div className="text-center py-12 text-muted-foreground">
          {enrich.searchQuery ? <>No matching positions. <button className="underline" onClick={() => enrich.setSearchQuery("")}>Clear search</button></>
            : enrich.unvaluedOnly ? "No missing valuations in this selection."
            : "No positions found. Import a CSV or add a position manually."}
        </div>
      )}

      {showAddDialog && <AddPositionDialog
        initialPortfolioId={portfolio?.id ?? null}
        open={showAddDialog}
        onOpenChange={(open) => { setShowAddDialog(open); if (!open) closeShortcut(); }}
        portfolios={enrich.portfolioDropdown}
        countryOptions={countryOptions}
        onValidateIdentifier={enrich.validateIdentifier}
        onSubmit={enrich.addPosition}
      />}

      <CsvUploadDialog
        open={showCsvDialog}
        onOpenChange={(open) => { setShowCsvDialog(open); if (!open) closeShortcut(); }}
        onComplete={handleCsvComplete}
      />
    </div>
  );
}
