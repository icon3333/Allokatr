"use client";

import { useEffect, useState, useSyncExternalStore } from "react";
import {
  Dialog, DialogContent, DialogHeader, DialogTitle, DialogFooter,
} from "@/components/ui/dialog";
import { Button } from "@/components/ui/button";
import {
  Select, SelectContent, SelectItem, SelectTrigger, SelectValue,
} from "@/components/ui/select";
import { Alert, AlertDescription } from "@/components/ui/alert";
import { Progress } from "@/components/ui/progress";
import { createUploadTracker } from "@/lib/csv-upload-state";

const tracker = createUploadTracker();

interface CsvUploadDialogProps {
  open: boolean;
  onOpenChange: (open: boolean) => void;
  onComplete: (handoffUrl: string, signal: AbortSignal) => void | Promise<void>;
}

export function CsvUploadDialog({ open, onOpenChange, onComplete }: CsvUploadDialogProps) {
  const { status, message, progress } = useSyncExternalStore(
    tracker.subscribe, tracker.snapshot, tracker.snapshot
  );
  useEffect(() => {
    if (open) return tracker.open(onComplete);
  }, [open, onComplete]);

  const active = status === "uploading" || status === "processing";
  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent className="sm:max-w-md">
        <DialogHeader>
          <DialogTitle>Import CSV</DialogTitle>
        </DialogHeader>

        {status === "failed" && (
          <Alert variant="destructive">
            <AlertDescription>{message}</AlertDescription>
          </Alert>
        )}
        {status === "idle" || status === "failed" ? (
          <UploadForm onCancel={() => onOpenChange(false)} />
        ) : (
          <>
            <div className="space-y-2" role="status">
              {active && <Progress aria-label="CSV import" value={progress ?? null} />}
              <p className="text-sm">{message}</p>
              {active && (
                <p className="text-xs text-muted-foreground">
                  The import continues if you close this dialog. Reopen it to check progress.
                </p>
              )}
              {status === "handoffFailed" && (
                <p className="text-sm">Could not open Review. Retry without uploading again.</p>
              )}
            </div>
            <DialogFooter>
              <Button variant="outline" onClick={() => onOpenChange(false)}>Close</Button>
              {status === "handoffFailed" && (
                <Button onClick={tracker.retryHandoff}>Retry Review</Button>
              )}
            </DialogFooter>
          </>
        )}
      </DialogContent>
    </Dialog>
  );
}

function UploadForm({ onCancel }: { onCancel: () => void }) {
  const [mode, setMode] = useState("replace");
  const [hasFile, setHasFile] = useState(false);

  return (
    <form className="space-y-4" onSubmit={(event) => {
      event.preventDefault();
      const body = new FormData(event.currentTarget);
      body.set("mode", mode);
      void tracker.upload(body);
    }}>
      <label className="block text-sm">
        CSV file (Parqet or IBKR)
        <input
          type="file"
          name="csv_file"
          accept=".csv"
          required
          className="mt-2 block w-full cursor-pointer border border-dashed border-border p-3 file:mr-3 file:cursor-pointer file:font-semibold focus-visible:outline-ring"
          onChange={(event) => setHasFile(!!event.target.files?.length)}
        />
      </label>
      <div>
        <label htmlFor="csv-mode" className="text-xs text-muted-foreground mb-1 block">Import mode</label>
        <Select value={mode} onValueChange={(value) => { if (value) setMode(value); }}>
          <SelectTrigger id="csv-mode" aria-describedby="csv-impact" className="text-sm">
            <SelectValue>{mode === "replace" ? "Replace broker holdings" : "Add or update"}</SelectValue>
          </SelectTrigger>
          <SelectContent>
            <SelectItem value="replace">Replace broker holdings</SelectItem>
            <SelectItem value="add">Add or update</SelectItem>
          </SelectContent>
        </Select>
        <p id="csv-impact" aria-live="polite" className="mt-2 text-sm text-muted-foreground">
          {mode === "replace"
            ? "Adds and updates holdings. Deletes this broker’s holdings missing from the CSV or reduced to zero shares. Manual holdings and other brokers are protected."
            : "Adds new holdings and updates matching holdings without deleting any positions."}
        </p>
      </div>
      <DialogFooter>
        <Button type="button" variant="outline" onClick={onCancel}>Cancel</Button>
        <Button type="submit" disabled={!hasFile}>
          {mode === "replace" ? "Replace broker holdings" : "Add or update holdings"}
        </Button>
      </DialogFooter>
    </form>
  );
}
