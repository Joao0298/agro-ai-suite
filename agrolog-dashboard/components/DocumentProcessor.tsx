import React, { useState, useCallback } from 'react';
import { OrderData } from '../types';
import { extractDataFromDocument } from '../services/geminiService';

interface DocumentProcessorProps {
  onDataExtracted: (data: OrderData) => void;
}

const CodeBlock: React.FC<{ data: object }> = ({ data }) => (
  <pre className="bg-muted/50 text-foreground p-3 rounded-md text-xs overflow-x-auto border border-border">
    {JSON.stringify(data, null, 2)}
  </pre>
);

const DocumentProcessor: React.FC<DocumentProcessorProps> = ({ onDataExtracted }) => {
  const [selectedFile, setSelectedFile] = useState<File | null>(null);
  const [isLoading, setIsLoading] = useState(false);
  const [extractedData, setExtractedData] = useState<OrderData | null>(null);
  const [error, setError] = useState<string | null>(null);

  const handleFileChange = (event: React.ChangeEvent<HTMLInputElement>) => {
    if (event.target.files && event.target.files.length > 0) {
      setSelectedFile(event.target.files[0]);
      setExtractedData(null);
      setError(null);
    }
  };

  const processDocument = useCallback(async () => {
    if (!selectedFile) {
      setError("Please select a file first.");
      return;
    }

    setIsLoading(true);
    setError(null);
    setExtractedData(null);

    try {
      const reader = new FileReader();
      reader.onload = async (e) => {
        const text = e.target?.result as string;
        try {
          const data = await extractDataFromDocument(text);
          setExtractedData(data);
          onDataExtracted(data); // Pass data to parent
        } catch (apiError: any) {
          setError(apiError.message || "An unknown error occurred during processing.");
        } finally {
          setIsLoading(false);
        }
      };
      reader.onerror = () => {
        setError("Failed to read the file.");
        setIsLoading(false);
      };
      reader.readAsText(selectedFile);
    } catch (err: any) {
      setError(err.message || "An unexpected error occurred.");
      setIsLoading(false);
    }
  }, [selectedFile, onDataExtracted]);

  return (
    <div className="space-y-4">
        <div className="grid grid-cols-1 md:grid-cols-2 gap-4 items-start">
            <div>
            <label className="w-full cursor-pointer bg-card border border-input hover:bg-accent text-foreground font-medium py-2 px-4 rounded-md transition duration-300 text-center block">
                <span>{selectedFile ? selectedFile.name : 'Choose a file...'}</span>
                <input id="file-upload" name="file-upload" type="file" className="sr-only" onChange={handleFileChange} accept=".txt,.md" />
            </label>
            
            <button
                onClick={processDocument}
                disabled={!selectedFile || isLoading}
                className="mt-3 w-full bg-agrolog-blue hover:opacity-90 text-white font-bold py-2 px-4 rounded-md transition duration-300 disabled:bg-gray-400 disabled:cursor-not-allowed flex items-center justify-center"
            >
                {isLoading ? 'Processing...' : 'Process with AI'}
            </button>
            </div>

            <div className="min-h-[150px]">
            <h3 className="font-semibold text-foreground mb-2">Extracted Data</h3>
            {error && <div className="bg-red-100 text-red-700 p-3 rounded-md text-sm">{error}</div>}
            {extractedData && <CodeBlock data={extractedData} />}
            {!extractedData && !error && (
                <div className="flex items-center justify-center h-full bg-muted/50 border-2 border-dashed border-border rounded-md">
                <p className="text-muted-foreground text-sm">JSON output</p>
                </div>
            )}
            </div>
        </div>
    </div>
  );
};

export default DocumentProcessor;