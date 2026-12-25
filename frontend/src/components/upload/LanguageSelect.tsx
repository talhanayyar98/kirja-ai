/** The drop-down for the language the letter is explained in. */
import { ChevronDownIcon, GlobeIcon } from "@/components/common/icons";
import { INPUT_STYLE } from "@/components/common/styles";
import type { OutputLanguage } from "@/lib/api-client";
import { describeLanguage, isOutputLanguage, OUTPUT_LANGUAGES } from "@/lib/languages";

type LanguageSelectProps = {
  value: OutputLanguage;
  onChange: (language: OutputLanguage) => void;
  disabled: boolean;
};

export function LanguageSelect({ value, onChange, disabled }: LanguageSelectProps) {
  function handleChange(chosen: string) {
    if (isOutputLanguage(chosen)) {
      onChange(chosen);
    }
  }

  return (
    <div className="flex flex-col gap-1.5 sm:w-72">
      <label htmlFor="output-language" className="text-sm font-medium">
        Explain the letter in
      </label>
      {/* A native select, so every browser and assistive technology knows how to use
              it; the globe and the arrow are drawn over it and let clicks pass through. */}
      <div className="relative">
        <GlobeIcon className="pointer-events-none absolute top-1/2 left-3.5 size-4.5 -translate-y-1/2 text-slate-500" />
        <select
          id="output-language"
          value={value}
          onChange={(event) => handleChange(event.target.value)}
          disabled={disabled}
          className={`w-full appearance-none pr-10 pl-10 ${INPUT_STYLE}`}
        >
          {OUTPUT_LANGUAGES.map((code) => (
            <option key={code} value={code}>
              {describeLanguage(code)}
            </option>
          ))}
        </select>
        <ChevronDownIcon className="pointer-events-none absolute top-1/2 right-3.5 size-4.5 -translate-y-1/2 text-slate-500" />
      </div>
    </div>
  );
}
