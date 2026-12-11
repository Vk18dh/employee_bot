import {
  deleteDocument,
  listDocuments,
  syncDocuments,
  uploadDocument,
} from "./apiClient.js";

/**
 * Controls the frosted-glass HR Admin Document Management modal.
 */
export class HrAdminPanel {
  constructor(authManager) {
    this.authManager = authManager;
    this.modal = document.getElementById("hr-docs-modal");
    this.closeBtn = document.getElementById("close-hr-docs-btn");
    this.statusEl = document.getElementById("hr-docs-status");
    this.listEl = document.getElementById("hr-docs-list");
    this.uploadForm = document.getElementById("hr-upload-form");
    this.fileInput = document.getElementById("hr-file-input");
    this.categoryInput = document.getElementById("hr-category-select");
    this.dateInput = document.getElementById("hr-effective-date");
    this.forceInput = document.getElementById("hr-force-reindex");
    this.uploadBtn = document.getElementById("hr-upload-submit");
    this.syncBtn = document.getElementById("hr-sync-btn");
    this.refreshBtn = document.getElementById("hr-refresh-btn");
    this._bindEvents();
  }

  _bindEvents() {
    this.closeBtn.addEventListener("click", () => this.close());
    this.modal.addEventListener("click", (event) => {
      if (event.target === this.modal) {
        this.close();
      }
    });
    this.refreshBtn.addEventListener("click", () => this.loadDocuments());
    this.syncBtn.addEventListener("click", () => this._handleSync());
    this.uploadForm.addEventListener("submit", (event) => {
      event.preventDefault();
      this._handleUpload();
    });
    this.listEl.addEventListener("click", (event) => {
      const delBtn = event.target.closest("button[data-delete-id]");
      if (delBtn) {
        this._handleDelete(delBtn.dataset.deleteId, delBtn.dataset.filename);
      }
    });
  }

  async open() {
    this.modal.classList.remove("hidden");
    this.setStatus("", "");
    await this.loadDocuments();
  }

  close() {
    this.modal.classList.add("hidden");
  }

  setStatus(message, kind = "") {
    if (!message) {
      this.statusEl.className = "hr-status hidden";
      this.statusEl.textContent = "";
      return;
    }
    this.statusEl.className = `hr-status ${kind}`.trim();
    this.statusEl.textContent = message;
  }

  _setBusy(busy) {
    this.uploadBtn.disabled = busy;
    this.syncBtn.disabled = busy;
    this.refreshBtn.disabled = busy;
  }

  async loadDocuments() {
    this._setBusy(true);
    try {
      const accessToken = await this.authManager.getAccessToken();
      const data = await listDocuments({ accessToken });
      this._renderList(data.documents || []);
    } catch (err) {
      this.setStatus(err.message || "Could not load HR documents.", "error");
    } finally {
      this._setBusy(false);
    }
  }

  _renderList(documents) {
    this.listEl.replaceChildren();
    if (documents.length === 0) {
      const empty = document.createElement("p");
      empty.className = "hr-empty";
      empty.textContent = "No HR policy documents are indexed yet.";
      this.listEl.appendChild(empty);
      return;
    }

    documents.forEach((doc) => {
      const row = document.createElement("div");
      row.className = "hr-doc-row";

      const info = document.createElement("div");
      info.className = "hr-doc-info";

      const title = document.createElement("div");
      title.className = "hr-doc-title";
      title.textContent = doc.source_filename;

      const meta = document.createElement("div");
      meta.className = "hr-doc-meta";
      const datePart = doc.effective_date ? ` · Effective ${doc.effective_date}` : "";
      meta.textContent = `${doc.policy_category || "general"} · ${doc.chunk_count} chunks${datePart}`;

      info.append(title, meta);

      const delBtn = document.createElement("button");
      delBtn.type = "button";
      delBtn.className = "btn-glass btn-danger";
      delBtn.textContent = "Delete";
      delBtn.dataset.deleteId = doc.document_id;
      delBtn.dataset.filename = doc.source_filename;

      row.append(info, delBtn);
      this.listEl.appendChild(row);
    });
  }

  async _handleUpload() {
    const file = this.fileInput.files?.[0];
    if (!file) {
      this.setStatus("Select a PDF, DOCX, or TXT policy file first.", "error");
      return;
    }

    this._setBusy(true);
    this.setStatus(`Uploading and indexing ${file.name}...`);
    try {
      const accessToken = await this.authManager.getAccessToken();
      const result = await uploadDocument({
        file,
        policyCategory: this.categoryInput.value,
        effectiveDate: this.dateInput.value,
        forceReindex: this.forceInput.checked,
        accessToken,
      });
      this.setStatus(
        `Indexed ${result.source_filename} (${result.chunks_indexed} chunks, status: ${result.status}).`,
        "ok"
      );
      this.uploadForm.reset();
      await this.loadDocuments();
    } catch (err) {
      this.setStatus(err.message || "Upload failed.", "error");
    } finally {
      this._setBusy(false);
    }
  }

  async _handleSync() {
    this._setBusy(true);
    this.setStatus("Syncing private Blob Storage container to Azure AI Search...");
    try {
      const accessToken = await this.authManager.getAccessToken();
      const res = await syncDocuments({
        forceReindex: this.forceInput.checked,
        accessToken,
      });
      this.setStatus(
        `Sync finished: ${res.processed} processed, ${res.skipped} skipped, ${res.failed} failed.`,
        res.failed > 0 ? "error" : "ok"
      );
      await this.loadDocuments();
    } catch (err) {
      this.setStatus(err.message || "Sync failed.", "error");
    } finally {
      this._setBusy(false);
    }
  }

  async _handleDelete(documentId, filename) {
    if (!window.confirm(`Delete "${filename}" from Blob Storage and Search index?`)) {
      return;
    }
    this._setBusy(true);
    this.setStatus(`Removing ${filename}...`);
    try {
      const accessToken = await this.authManager.getAccessToken();
      const res = await deleteDocument({ documentId, accessToken });
      this.setStatus(
        `Deleted ${filename} (${res.chunks_removed} search chunks removed).`,
        "ok"
      );
      await this.loadDocuments();
    } catch (err) {
      this.setStatus(err.message || "Delete failed.", "error");
    } finally {
      this._setBusy(false);
    }
  }
}
