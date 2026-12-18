import React, { useRef, useState } from "react";
import { ImagePlus, Loader2, Upload } from "lucide-react";
import { uploadProductImage } from "../api";

interface ImageUploadFieldProps {
  label?: string;
  value: string;
  onChange: (url: string) => void;
}

export const ImageUploadField: React.FC<ImageUploadFieldProps> = ({
  label = "Product Photo",
  value,
  onChange,
}) => {
  const inputRef = useRef<HTMLInputElement>(null);
  const [uploading, setUploading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const handleFile = async (file: File) => {
    setError(null);
    if (file.size > 5 * 1024 * 1024) {
      setError("Image must be under 5 MB.");
      return;
    }
    try {
      setUploading(true);
      const url = await uploadProductImage(file);
      onChange(url);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Upload failed");
    } finally {
      setUploading(false);
    }
  };

  return (
    <div>
      <label className="mb-1.5 block text-[12.5px] font-semibold text-[#292929]">{label}</label>
      <div className="flex items-center gap-3.5 rounded-[8px] border border-[#D3D4D4] bg-[#F8F9F9] p-3">
        <div className="flex h-14 w-14 shrink-0 items-center justify-center overflow-hidden rounded-[8px] border border-[#EAEBEB] bg-white">
          {value ? (
            <img src={value} alt="Product preview" className="h-full w-full object-cover" />
          ) : (
            <ImagePlus className="h-5 w-5 text-[#A3A3A3]" />
          )}
        </div>
        <div className="min-w-0 flex-1">
          <input
            ref={inputRef}
            type="file"
            accept="image/png,image/jpeg,image/webp,image/gif"
            className="hidden"
            onChange={(e) => {
              const f = e.target.files?.[0];
              if (f) handleFile(f);
            }}
          />
          <button
            type="button"
            disabled={uploading}
            onClick={() => inputRef.current?.click()}
            className="q-btn-secondary !px-3 !py-1.5 !text-[12.5px]"
          >
            {uploading ? (
              <Loader2 className="h-3.5 w-3.5 animate-spin" />
            ) : (
              <Upload className="h-3.5 w-3.5" />
            )}
            <span>{value ? "Change photo" : "Upload photo"}</span>
          </button>
          <p className="mt-1 text-[11.5px] text-[#777777]">PNG, JPG, or WEBP (max 5 MB)</p>
          {error && <p className="mt-1 text-[11.5px] font-medium text-[#E84040]">{error}</p>}
        </div>
      </div>
    </div>
  );
};
