import { useState, useCallback, useRef, useEffect, useMemo } from "react";
import { useParams, useNavigate, useLocation } from "react-router-dom";
import {
  HiArrowLeft,
  HiDocumentText,
  HiDownload,
  HiRefresh,
  HiPencil,
  HiEye,
  HiSave,
  HiCheck,
} from "react-icons/hi";
import { saveDocument } from "../utils/documentStorage";
import { useAuth } from "../auth/AuthContext";

interface TemplateField {
  id: string;
  key: string;
  label: string;
  source_header: string | null;
  field_type: string;
  required: boolean;
  order_index: number;
  section: string;
}

interface Template {
  id: string;
  name: string;
  company_id: string;
  service_line?: string;
  doc_type: string;
  layout_html: string | null;
  fields: TemplateField[];
  created_at: string;
}

interface FilledTemplate extends Template {
  filled_at?: string;
  field_values?: Record<string, any>;
}

interface LineItem {
  item_no?: number;
  item_description?: string;
  item_quantity?: number;
  item_unit?: string;
  item_unit_price?: number;
  item_subtotal?: number;
  [key: string]: any;
}

type ViewState = "upload" | "processing" | "result";
type ResultTab = "edit" | "preview";

export default function UseTemplatePage() {
  const { templateId } = useParams<{ templateId: string }>();
  const navigate = useNavigate();
  const location = useLocation();
  const locationState = location.state as { docType?: string } | null;
  const { user } = useAuth();

  const [viewState, setViewState] = useState<ViewState>("upload");
  const [resultTab, setResultTab] = useState<ResultTab>("preview");
  const [template, setTemplate] = useState<Template | null>(null);
  const [filledTemplate, setFilledTemplate] = useState<FilledTemplate | null>(
    null,
  );
  const [filledHtml, setFilledHtml] = useState<string | null>(null);
  const [isLoadingTemplate, setIsLoadingTemplate] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [uploadedFile, setUploadedFile] = useState<File | null>(null);
  const [isDragging, setIsDragging] = useState(false);
  const [processingStatus, setProcessingStatus] = useState("");
  const [editedValues, setEditedValues] = useState<Record<string, any>>({});
  const [lineItems, setLineItems] = useState<LineItem[]>([]);
  const [isSaving, setIsSaving] = useState(false);
  const [isSaved, setIsSaved] = useState(false);

  const dragCounter = useRef(0);
  const fileInputRef = useRef<HTMLInputElement>(null);

  // Fetch template details on mount
  useEffect(() => {
    const fetchTemplate = async () => {
      if (!templateId) {
        setError("No template ID provided");
        setIsLoadingTemplate(false);
        return;
      }

      try {
        setIsLoadingTemplate(true);
        const response = await fetch(
          `http://127.0.0.1:5000/api/templates/${templateId}`,
        );

        if (!response.ok) {
          throw new Error("Template not found");
        }

        const data = await response.json();
        setTemplate(data.template);
      } catch (err) {
        setError(
          err instanceof Error ? err.message : "Failed to load template",
        );
      } finally {
        setIsLoadingTemplate(false);
      }
    };

    fetchTemplate();
  }, [templateId]);

  // Group fields by section for the edit form
  const fieldsBySection = useMemo(() => {
    if (!filledTemplate?.fields) return {};

    const sections: Record<string, TemplateField[]> = {};
    filledTemplate.fields
      .filter((f) => f.field_type !== "table") // Exclude table fields, handle line items separately
      .sort((a, b) => a.order_index - b.order_index)
      .forEach((field) => {
        const section = field.section || "Other";
        if (!sections[section]) {
          sections[section] = [];
        }
        sections[section].push(field);
      });
    return sections;
  }, [filledTemplate]);

  const handleDragEnter = useCallback((e: React.DragEvent) => {
    e.preventDefault();
    e.stopPropagation();
    dragCounter.current++;
    if (e.dataTransfer.items && e.dataTransfer.items.length > 0) {
      setIsDragging(true);
    }
  }, []);

  const handleDragLeave = useCallback((e: React.DragEvent) => {
    e.preventDefault();
    e.stopPropagation();
    dragCounter.current--;
    if (dragCounter.current === 0) {
      setIsDragging(false);
    }
  }, []);

  const handleDragOver = useCallback((e: React.DragEvent) => {
    e.preventDefault();
    e.stopPropagation();
  }, []);

  const handleDrop = useCallback((e: React.DragEvent) => {
    e.preventDefault();
    e.stopPropagation();
    setIsDragging(false);
    dragCounter.current = 0;

    const files = e.dataTransfer.files;
    if (files && files.length > 0) {
      const file = files[0];
      if (file.type === "application/pdf") {
        setUploadedFile(file);
      } else {
        alert("Please upload a PDF file");
      }
    }
  }, []);

  const handleFileSelect = useCallback(
    (e: React.ChangeEvent<HTMLInputElement>) => {
      const files = e.target.files;
      if (files && files.length > 0) {
        const file = files[0];
        if (file.type === "application/pdf") {
          setUploadedFile(file);
        } else {
          alert("Please upload a PDF file");
        }
      }
      if (fileInputRef.current) {
        fileInputRef.current.value = "";
      }
    },
    [],
  );

  const handleBrowseClick = () => {
    fileInputRef.current?.click();
  };

  const handleAutofill = async () => {
    if (!uploadedFile || !templateId) return;

    setViewState("processing");
    setProcessingStatus("Uploading PDF...");
    setError(null);

    try {
      const formData = new FormData();
      formData.append("file", uploadedFile);
      formData.append("template_id", templateId);
      if (user?.id) formData.append("user_id", user.id);
      if (template?.service_line) {
        formData.append("service_line", template.service_line);
      }
      formData.append("doc_type", locationState?.docType || "quotation");

      setProcessingStatus("Extracting data from PDF...");

      const response = await fetch("http://127.0.0.1:5000/api/autofill", {
        method: "POST",
        body: formData,
      });

      if (!response.ok) {
        const errorData = await response.json();
        throw new Error(errorData.error || "Autofill failed");
      }

      setProcessingStatus("Filling template...");
      const result = await response.json();

      // Set the filled template and HTML
      setFilledTemplate(result.template);
      setFilledHtml(result.html || null);

      // Initialize edited values from multiple sources
      const values: Record<string, any> = {};

      // 1. First, extract values from the template fields array
      // Each field has a 'value' property containing the extracted data
      if (result.template?.fields) {
        result.template.fields.forEach((field: any) => {
          if (field.value !== null && field.value !== undefined) {
            values[field.key] = field.value;
          }
        });
      }

      // 2. Merge in raw extracted_data (may have additional fields not in template)
      if (result.extracted_data) {
        // Add any flat values from extracted_data
        Object.keys(result.extracted_data).forEach((key) => {
          const value = result.extracted_data[key];
          // Skip arrays (like line_items) and objects
          if (
            value !== null &&
            value !== undefined &&
            !Array.isArray(value) &&
            typeof value !== "object"
          ) {
            if (!(key in values)) {
              values[key] = value;
            }
          }
        });

        // Handle line items if present
        if (
          result.extracted_data.line_items &&
          Array.isArray(result.extracted_data.line_items)
        ) {
          setLineItems(result.extracted_data.line_items);
        }
      }

      setEditedValues(values);
      setViewState("result");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Autofill failed");
      setViewState("upload");
    }
  };

  const handleFieldChange = (key: string, value: any) => {
    setEditedValues((prev) => ({
      ...prev,
      [key]: value,
    }));
  };

  const handleLineItemChange = (index: number, key: string, value: any) => {
    setLineItems((prev) => {
      const updated = [...prev];
      updated[index] = { ...updated[index], [key]: value };
      return updated;
    });
  };

  const handleDownloadHtml = () => {
    if (!filledHtml) return;

    const blob = new Blob([filledHtml], { type: "text/html" });
    const url = URL.createObjectURL(blob);
    const link = document.createElement("a");
    link.href = url;
    link.download = `${template?.name || "filled-template"}.html`;
    document.body.appendChild(link);
    link.click();
    document.body.removeChild(link);
    URL.revokeObjectURL(url);
  };

  const handleSaveDocument = async () => {
    if (!template || !uploadedFile) return;

    setIsSaving(true);
    try {
      await saveDocument({
        templateId: template.id,
        templateName: template.name,
        docType: template.doc_type,
        fileName: uploadedFile.name,
        fieldValues: editedValues,
        lineItems: lineItems,
        html: filledHtml,
      });
      setIsSaved(true);
      // Reset saved status after 3 seconds
      setTimeout(() => setIsSaved(false), 3000);
    } catch (error) {
      console.error("Failed to save document:", error);
      alert("Failed to save document");
    } finally {
      setIsSaving(false);
    }
  };

  const handleReset = () => {
    setUploadedFile(null);
    setFilledTemplate(null);
    setFilledHtml(null);
    setEditedValues({});
    setLineItems([]);
    setIsSaved(false);
    setViewState("upload");
    setError(null);
  };

  const getInputType = (fieldType: string) => {
    switch (fieldType) {
      case "date":
        return "date";
      case "number":
      case "currency":
        return "number";
      default:
        return "text";
    }
  };

  const formatFileSize = (bytes: number): string => {
    if (bytes === 0) return "0 B";
    const k = 1024;
    const sizes = ["B", "KB", "MB", "GB"];
    const i = Math.floor(Math.log(bytes) / Math.log(k));
    return `${parseFloat((bytes / Math.pow(k, i)).toFixed(1))} ${sizes[i]}`;
  };

  // Loading state
  if (isLoadingTemplate) {
    return (
      <div className="min-h-screen bg-[#F5F5F7] flex items-center justify-center">
        <div className="text-center">
          <div className="inline-block animate-spin rounded-full h-12 w-12 border-b-2 border-purple-600 mb-4"></div>
          <p className="text-gray-600">Loading template...</p>
        </div>
      </div>
    );
  }

  // Error state - template not found
  if (error && viewState === "upload" && !template) {
    return (
      <div className="min-h-screen bg-[#F5F5F7] flex items-center justify-center p-8">
        <div className="bg-white rounded-2xl shadow-sm border border-gray-100 p-8 max-w-md w-full text-center">
          <div className="w-16 h-16 bg-red-100 rounded-full flex items-center justify-center mx-auto mb-4">
            <HiDocumentText className="text-3xl text-red-500" />
          </div>
          <h2 className="text-xl font-semibold text-gray-900 mb-2">
            Template Not Found
          </h2>
          <p className="text-gray-500 mb-6">{error}</p>
          <button
            onClick={() => navigate("/library")}
            className="px-6 py-2.5 bg-[#8B5CF6] text-white font-medium rounded-xl hover:bg-[#7C3AED] transition-colors"
          >
            Back to Library
          </button>
        </div>
      </div>
    );
  }

  return (
    <div className="min-h-screen bg-[#F5F5F7]">
      {/* Header */}
      <header className="bg-white border-b border-gray-100 px-6 py-4 sticky top-0 z-10">
        <div className="max-w-7xl mx-auto flex items-center justify-between">
          <div className="flex items-center gap-4">
            <button
              onClick={() => navigate("/library")}
              className="flex items-center gap-2 px-3 py-2 text-gray-600 hover:text-gray-900 hover:bg-gray-100 rounded-lg transition-colors"
            >
              <HiArrowLeft className="text-lg" />
              <span className="font-medium">Back</span>
            </button>
            <div className="h-6 w-px bg-gray-200" />
            <div>
              <h1 className="text-lg font-semibold text-gray-900">
                {viewState === "result" ? "Autofill Result" : "Use Template"}
              </h1>
              {template && (
                <p className="text-sm text-gray-500 truncate max-w-md">
                  {template.name}
                </p>
              )}
            </div>
          </div>

          {viewState === "result" && (
            <div className="flex items-center gap-3">
              <button
                onClick={handleReset}
                className="flex items-center gap-2 px-4 py-2 text-gray-700 hover:bg-gray-100 rounded-lg transition-colors"
              >
                <HiRefresh className="text-lg" />
                <span className="font-medium">Upload Another</span>
              </button>
              <button
                onClick={handleSaveDocument}
                disabled={isSaving || isSaved}
                className={`flex items-center gap-2 px-4 py-2 font-medium rounded-lg transition-colors ${
                  isSaved
                    ? "bg-green-500 text-white"
                    : "bg-[#8B5CF6] text-white hover:bg-[#7C3AED]"
                } disabled:opacity-70`}
              >
                {isSaving ? (
                  <>
                    <div className="w-4 h-4 border-2 border-white border-t-transparent rounded-full animate-spin" />
                    <span>Saving...</span>
                  </>
                ) : isSaved ? (
                  <>
                    <HiCheck className="text-lg" />
                    <span>Saved!</span>
                  </>
                ) : (
                  <>
                    <HiSave className="text-lg" />
                    <span>Save Document</span>
                  </>
                )}
              </button>
              <button
                onClick={handleDownloadHtml}
                disabled={!filledHtml}
                className="flex items-center gap-2 px-4 py-2 bg-gray-600 text-white font-medium rounded-lg hover:bg-gray-700 transition-colors disabled:opacity-50 disabled:cursor-not-allowed"
              >
                <HiDownload className="text-lg" />
                <span>Download HTML</span>
              </button>
            </div>
          )}
        </div>
      </header>

      {/* Main Content */}
      <main className="max-w-7xl mx-auto p-6">
        {/* Upload State */}
        {viewState === "upload" && (
          <div className="max-w-3xl mx-auto">
            {/* Template Info Card */}
            {template && (
              <div className="bg-white rounded-2xl shadow-sm border border-gray-100 p-6 mb-6">
                <div className="flex items-start gap-4">
                  <div className="w-12 h-12 bg-purple-100 rounded-xl flex items-center justify-center flex-shrink-0">
                    <HiDocumentText className="text-2xl text-purple-600" />
                  </div>
                  <div className="flex-1 min-w-0">
                    <h2 className="text-lg font-semibold text-gray-900 mb-1">
                      {template.name}
                    </h2>
                    <div className="flex flex-wrap items-center gap-3 text-sm text-gray-500">
                      <span className="px-2.5 py-0.5 bg-purple-100 text-purple-700 rounded-full font-medium capitalize">
                        {template.doc_type}
                      </span>
                      <span>{template.fields?.length || 0} fields</span>
                      <span>
                        Created{" "}
                        {new Date(template.created_at).toLocaleDateString()}
                      </span>
                    </div>
                  </div>
                </div>
              </div>
            )}

            {/* Upload Area */}
            <div className="bg-white rounded-2xl shadow-sm border border-gray-100 overflow-hidden">
              <div className="p-6 border-b border-gray-100">
                <h3 className="text-lg font-semibold text-gray-900">
                  Upload PDF to Autofill
                </h3>
                <p className="text-sm text-gray-500 mt-1">
                  Upload a PDF document and we'll extract the data to fill the
                  template automatically
                </p>
              </div>

              <div className="p-6">
                {error && (
                  <div className="mb-4 p-4 bg-red-50 border border-red-200 rounded-xl text-red-700 text-sm">
                    {error}
                  </div>
                )}

                <div
                  onDragEnter={handleDragEnter}
                  onDragLeave={handleDragLeave}
                  onDragOver={handleDragOver}
                  onDrop={handleDrop}
                  className={`border-2 border-dashed rounded-xl p-12 text-center transition-all duration-200 ${
                    isDragging
                      ? "border-purple-500 bg-purple-50"
                      : uploadedFile
                        ? "border-green-300 bg-green-50"
                        : "border-gray-300 bg-gray-50 hover:border-gray-400"
                  }`}
                >
                  <input
                    ref={fileInputRef}
                    type="file"
                    accept=".pdf"
                    onChange={handleFileSelect}
                    className="hidden"
                  />

                  {uploadedFile ? (
                    <div className="space-y-4">
                      <div className="w-16 h-16 bg-green-100 rounded-xl flex items-center justify-center mx-auto">
                        <HiDocumentText className="text-3xl text-green-600" />
                      </div>
                      <div>
                        <p className="font-medium text-gray-900">
                          {uploadedFile.name}
                        </p>
                        <p className="text-sm text-gray-500">
                          {formatFileSize(uploadedFile.size)}
                        </p>
                      </div>
                      <div className="flex items-center justify-center gap-3">
                        <button
                          onClick={handleBrowseClick}
                          className="px-4 py-2 text-gray-700 hover:bg-gray-100 rounded-lg transition-colors font-medium"
                        >
                          Change File
                        </button>
                        <button
                          onClick={handleAutofill}
                          className="px-6 py-2.5 bg-[#8B5CF6] text-white font-medium rounded-xl hover:bg-[#7C3AED] transition-colors"
                        >
                          Extract & Autofill
                        </button>
                      </div>
                    </div>
                  ) : (
                    <div className="space-y-4">
                      <div
                        className={`text-5xl transition-transform duration-200 ${isDragging ? "scale-110" : ""}`}
                      >
                        {isDragging ? "📥" : "📄"}
                      </div>
                      <div>
                        <p className="text-lg font-medium text-gray-700">
                          {isDragging
                            ? "Drop your PDF here"
                            : "Drag & drop your PDF here"}
                        </p>
                        <p className="text-sm text-gray-500 mt-1">
                          or click to browse
                        </p>
                      </div>
                      <button
                        onClick={handleBrowseClick}
                        className="px-6 py-2.5 bg-[#8B5CF6] text-white font-medium rounded-xl hover:bg-[#7C3AED] transition-colors"
                      >
                        Browse Files
                      </button>
                      <p className="text-xs text-gray-400">
                        Only PDF files are supported
                      </p>
                    </div>
                  )}
                </div>
              </div>
            </div>
          </div>
        )}

        {/* Processing State */}
        {viewState === "processing" && (
          <div className="max-w-md mx-auto">
            <div className="bg-white rounded-2xl shadow-sm border border-gray-100 p-12 text-center">
              <div className="relative w-20 h-20 mx-auto mb-6">
                <div className="absolute inset-0 rounded-full border-4 border-purple-100"></div>
                <div className="absolute inset-0 rounded-full border-4 border-purple-600 border-t-transparent animate-spin"></div>
                <div className="absolute inset-4 bg-purple-100 rounded-full flex items-center justify-center">
                  <HiDocumentText className="text-2xl text-purple-600" />
                </div>
              </div>
              <h3 className="text-xl font-semibold text-gray-900 mb-2">
                Processing Document
              </h3>
              <p className="text-gray-500">{processingStatus}</p>
              {uploadedFile && (
                <p className="text-sm text-gray-400 mt-4">
                  {uploadedFile.name}
                </p>
              )}
            </div>
          </div>
        )}

        {/* Result State */}
        {viewState === "result" && filledTemplate && (
          <div className="space-y-6">
            {/* Result Tabs */}
            <div className="bg-white rounded-2xl shadow-sm border border-gray-100 overflow-hidden">
              <div className="flex border-b border-gray-100">
                <button
                  onClick={() => setResultTab("preview")}
                  className={`flex items-center gap-2 px-6 py-4 font-medium transition-colors ${
                    resultTab === "preview"
                      ? "text-purple-600 border-b-2 border-purple-600"
                      : "text-gray-500 hover:text-gray-700"
                  }`}
                >
                  <HiEye className="text-lg" />
                  Preview
                </button>
                <button
                  onClick={() => setResultTab("edit")}
                  className={`flex items-center gap-2 px-6 py-4 font-medium transition-colors ${
                    resultTab === "edit"
                      ? "text-purple-600 border-b-2 border-purple-600"
                      : "text-gray-500 hover:text-gray-700"
                  }`}
                >
                  <HiPencil className="text-lg" />
                  Edit Fields
                </button>
              </div>

              {/* Preview Tab Content */}
              {resultTab === "preview" && (
                <div className="p-6">
                  {filledHtml ? (
                    <div className="bg-gray-50 rounded-xl p-6">
                      <div className="bg-white shadow-lg rounded-lg border border-gray-200 overflow-hidden max-w-4xl mx-auto">
                        <iframe
                          srcDoc={filledHtml}
                          className="w-full border-0"
                          style={{
                            minHeight: "800px",
                            height: "auto",
                            display: "block",
                          }}
                          title="Filled Template Preview"
                          sandbox="allow-same-origin"
                        />
                      </div>
                    </div>
                  ) : (
                    <div className="text-center py-12">
                      <HiDocumentText className="text-6xl text-gray-300 mx-auto mb-4" />
                      <p className="text-gray-500">No HTML preview available</p>
                    </div>
                  )}
                </div>
              )}

              {/* Edit Tab Content */}
              {resultTab === "edit" && (
                <div className="p-6">
                  <div className="max-w-4xl mx-auto space-y-8">
                    {/* Document Summary */}
                    <div className="bg-gradient-to-br from-purple-50 to-indigo-50 rounded-xl p-6 border border-purple-100">
                      <h3 className="text-lg font-semibold text-gray-900 mb-4">
                        Document Summary
                      </h3>
                      <div className="grid grid-cols-2 md:grid-cols-4 gap-4">
                        {editedValues.company_name && (
                          <div>
                            <p className="text-xs font-medium text-gray-500 uppercase tracking-wide">
                              Company
                            </p>
                            <p className="text-sm font-semibold text-gray-900 mt-1">
                              {editedValues.company_name}
                            </p>
                          </div>
                        )}
                        {editedValues.customer_name && (
                          <div>
                            <p className="text-xs font-medium text-gray-500 uppercase tracking-wide">
                              Customer
                            </p>
                            <p className="text-sm font-semibold text-gray-900 mt-1">
                              {editedValues.customer_name}
                            </p>
                          </div>
                        )}
                        {editedValues.quotation_date && (
                          <div>
                            <p className="text-xs font-medium text-gray-500 uppercase tracking-wide">
                              Date
                            </p>
                            <p className="text-sm font-semibold text-gray-900 mt-1">
                              {editedValues.quotation_date}
                            </p>
                          </div>
                        )}
                        {editedValues.total_amount_mop && (
                          <div>
                            <p className="text-xs font-medium text-gray-500 uppercase tracking-wide">
                              Total
                            </p>
                            <p className="text-sm font-semibold text-purple-600 mt-1">
                              MOP{" "}
                              {parseFloat(
                                editedValues.total_amount_mop,
                              ).toLocaleString(undefined, {
                                minimumFractionDigits: 2,
                              })}
                            </p>
                          </div>
                        )}
                      </div>
                    </div>

                    {/* Field Sections */}
                    {Object.entries(fieldsBySection).map(
                      ([sectionName, fields]) => (
                        <div
                          key={sectionName}
                          className="bg-white rounded-xl border border-gray-200 overflow-hidden"
                        >
                          <div className="bg-gray-50 px-6 py-4 border-b border-gray-200">
                            <h4 className="font-semibold text-gray-900">
                              {sectionName}
                            </h4>
                          </div>
                          <div className="p-6">
                            <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
                              {fields.map((field) => (
                                <div
                                  key={field.id}
                                  className={
                                    field.field_type === "textarea"
                                      ? "md:col-span-2"
                                      : ""
                                  }
                                >
                                  <label className="block text-sm font-medium text-gray-700 mb-1">
                                    {field.label}
                                    {field.required && (
                                      <span className="text-red-500 ml-1">
                                        *
                                      </span>
                                    )}
                                  </label>
                                  {field.field_type === "textarea" ? (
                                    <textarea
                                      value={editedValues[field.key] || ""}
                                      onChange={(e) =>
                                        handleFieldChange(
                                          field.key,
                                          e.target.value,
                                        )
                                      }
                                      rows={3}
                                      className="w-full px-4 py-2.5 border border-gray-300 rounded-lg focus:ring-2 focus:ring-purple-500 focus:border-transparent transition-shadow resize-none"
                                      placeholder={`Enter ${field.label.toLowerCase()}`}
                                    />
                                  ) : (
                                    <input
                                      type={getInputType(field.field_type)}
                                      value={editedValues[field.key] || ""}
                                      onChange={(e) =>
                                        handleFieldChange(
                                          field.key,
                                          e.target.value,
                                        )
                                      }
                                      className="w-full px-4 py-2.5 border border-gray-300 rounded-lg focus:ring-2 focus:ring-purple-500 focus:border-transparent transition-shadow"
                                      placeholder={`Enter ${field.label.toLowerCase()}`}
                                      step={
                                        field.field_type === "currency"
                                          ? "0.01"
                                          : undefined
                                      }
                                    />
                                  )}
                                </div>
                              ))}
                            </div>
                          </div>
                        </div>
                      ),
                    )}

                    {/* Line Items Table */}
                    {lineItems.length > 0 && (
                      <div className="bg-white rounded-xl border border-gray-200 overflow-hidden">
                        <div className="bg-gray-50 px-6 py-4 border-b border-gray-200">
                          <h4 className="font-semibold text-gray-900">
                            Line Items
                          </h4>
                        </div>
                        <div className="overflow-x-auto">
                          <table className="w-full">
                            <thead className="bg-gray-50">
                              <tr>
                                <th className="px-4 py-3 text-left text-xs font-semibold text-gray-600 uppercase tracking-wider">
                                  #
                                </th>
                                <th className="px-4 py-3 text-left text-xs font-semibold text-gray-600 uppercase tracking-wider">
                                  Description
                                </th>
                                <th className="px-4 py-3 text-right text-xs font-semibold text-gray-600 uppercase tracking-wider">
                                  Qty
                                </th>
                                <th className="px-4 py-3 text-left text-xs font-semibold text-gray-600 uppercase tracking-wider">
                                  Unit
                                </th>
                                <th className="px-4 py-3 text-right text-xs font-semibold text-gray-600 uppercase tracking-wider">
                                  Unit Price
                                </th>
                                <th className="px-4 py-3 text-right text-xs font-semibold text-gray-600 uppercase tracking-wider">
                                  Subtotal
                                </th>
                              </tr>
                            </thead>
                            <tbody className="divide-y divide-gray-200">
                              {lineItems.map((item, index) => (
                                <tr key={index} className="hover:bg-gray-50">
                                  <td className="px-4 py-3">
                                    <input
                                      type="number"
                                      value={item.item_no || index + 1}
                                      onChange={(e) =>
                                        handleLineItemChange(
                                          index,
                                          "item_no",
                                          parseInt(e.target.value),
                                        )
                                      }
                                      className="w-16 px-2 py-1 border border-gray-300 rounded text-center text-sm"
                                    />
                                  </td>
                                  <td className="px-4 py-3">
                                    <input
                                      type="text"
                                      value={item.item_description || ""}
                                      onChange={(e) =>
                                        handleLineItemChange(
                                          index,
                                          "item_description",
                                          e.target.value,
                                        )
                                      }
                                      className="w-full px-2 py-1 border border-gray-300 rounded text-sm"
                                    />
                                  </td>
                                  <td className="px-4 py-3">
                                    <input
                                      type="number"
                                      value={item.item_quantity || ""}
                                      onChange={(e) =>
                                        handleLineItemChange(
                                          index,
                                          "item_quantity",
                                          parseFloat(e.target.value),
                                        )
                                      }
                                      className="w-20 px-2 py-1 border border-gray-300 rounded text-right text-sm"
                                    />
                                  </td>
                                  <td className="px-4 py-3">
                                    <input
                                      type="text"
                                      value={item.item_unit || ""}
                                      onChange={(e) =>
                                        handleLineItemChange(
                                          index,
                                          "item_unit",
                                          e.target.value,
                                        )
                                      }
                                      className="w-20 px-2 py-1 border border-gray-300 rounded text-sm"
                                    />
                                  </td>
                                  <td className="px-4 py-3">
                                    <input
                                      type="number"
                                      value={item.item_unit_price || ""}
                                      onChange={(e) =>
                                        handleLineItemChange(
                                          index,
                                          "item_unit_price",
                                          parseFloat(e.target.value),
                                        )
                                      }
                                      step="0.01"
                                      className="w-28 px-2 py-1 border border-gray-300 rounded text-right text-sm"
                                    />
                                  </td>
                                  <td className="px-4 py-3">
                                    <input
                                      type="number"
                                      value={item.item_subtotal || ""}
                                      onChange={(e) =>
                                        handleLineItemChange(
                                          index,
                                          "item_subtotal",
                                          parseFloat(e.target.value),
                                        )
                                      }
                                      step="0.01"
                                      className="w-28 px-2 py-1 border border-gray-300 rounded text-right text-sm"
                                    />
                                  </td>
                                </tr>
                              ))}
                            </tbody>
                          </table>
                        </div>
                      </div>
                    )}
                  </div>
                </div>
              )}
            </div>
          </div>
        )}
      </main>
    </div>
  );
}
