# Quotation Output Schema and Samples

This directory contains the JSON schema and sample outputs for the quotation extraction API.

## Schema

`quotation-output-schema.json` - JSON Schema Draft 7 schema defining the structure of the API response.

### Response Structure

The API returns a JSON object with the following structure:

```json
{
  "success": boolean,
  "data": {
    "company_name": string,
    "client_name": string,
    "quotation_number": string,
    "quotation_date": string,
    "address": string | null,
    "project_name": string | null,
    "currency": string,
    "line_items": [
      {
        "line_no": integer,
        "description": string,
        "quantity": number,
        "unit": string,
        "unit_price_mop": number,
        "subtotal_mop": number
      }
    ],
    "subtotal_mop": number,
    "project_discount_mop": number | null,
    "total_mop": number
  },
  "html": string | null
}
```

### Fields

- **success**: Indicates whether the extraction was successful
- **data**: Contains the structured quotation data extracted from the PDF
- **html**: HTML representation of the original PDF document (if available)

## Sample Outputs

The `samples/` directory contains example JSON responses:

- `sample-quotation-output-1.json` - Example with Chinese content
- `sample-quotation-output-2.json` - Example with English content

Each sample includes:
- Complete extracted data structure
- HTML representation of the PDF with styling

## Usage

You can validate your API responses against the schema using any JSON Schema validator.
