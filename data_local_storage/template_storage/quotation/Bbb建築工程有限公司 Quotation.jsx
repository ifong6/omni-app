const Template = ({ props, setProps }) => {
  const formatCurrency = (amount) => {
    const num = Number(amount);
    if (isNaN(num)) return '—';
    return '$' + num.toLocaleString('en-US', { minimumFractionDigits: 2, maximumFractionDigits: 2 });
  };
  const addItem = () => {
    setProps(prev => ({
      ...prev,
      items: [...prev.items, {
        id: Date.now().toString(),
        description: '{{description}}',
        quantity: 1,
        unit: '{{unit}}',
        unit_price: 0,
        discount: 0
      }]
    }));
  };

  const deleteItem = (index) => {
    setProps(prev => ({
      ...prev,
      items: prev.items.filter((_, i) => i !== index)
    }));
  };

  const updateItem = (index, field, value) => {
    setProps(prev => ({
      ...prev,
      items: prev.items.map((item, i) =>
        i === index ? { ...item, [field]: value } : item
      )
    }));
  };

  const calculateTotal = () => {
    return props.items.reduce((total, item) => {
      const quantity = parseFloat(item.quantity) || 0;
      const unitPrice = parseFloat(item.unit_price) || 0;
      const discount = parseFloat(item.discount) || 0;
      return total + (quantity * unitPrice - discount);
    }, 0);
  };

  return (
    <div className="relative w-full font-sans text-sm pb-20">
      <style>
        {`
          @media print {
            body { margin: 0; padding: 20mm; }
            .no-print { display: none; }
            table { page-break-inside: avoid; }
            tr { page-break-inside: avoid; }
            input:focus, textarea:focus { border: none !important; background: transparent !important; }
          }
        `}
      </style>

      <header style={{ textAlign: 'center', marginBottom: '30px', borderBottom: '2px solid #d1d5db', paddingBottom: '20px' }}>
        <h1 style={{ fontSize: '20px', fontWeight: 'bold', margin: '0 0 10px 0', }}>
          浚 珀 工 程 顧 問 有 限 公 司
        </h1>
        <div style={{ fontSize: '16px', marginBottom: '10px' }}>
          CHUNPAK ENGINEERING CONSULTANCY, LTD.
        </div>
        <h2 style={{ fontSize: '18px', fontWeight: 'bold', margin: '10px 0', }}>
          報價單 Quotation
        </h2>
      </header>

      <section className="meta-info mb-6">
        <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: '20px', marginBottom: '30px' }}>
          <div>
            <div style={{ display: 'flex', marginBottom: '8px' }}>
              <span style={{ fontWeight: 'bold', minWidth: '80px', whiteSpace: 'nowrap', flexShrink: 0 }}>客戶：</span>
              <input 
                value={props.customer_name}
                onChange={(e) => setProps(prev => ({ ...prev, customer_name: e.target.value }))}
                className="bg-transparent border-none outline-none w-full focus:border-b focus:border-blue-300 focus:bg-blue-50/30"
                style={{ font: 'inherit', color: 'inherit', padding: 0, borderBottom: '1px solid #e5e7eb' }}
              />
            </div>
            <div style={{ display: 'flex', marginBottom: '8px' }}>
              <span style={{ fontWeight: 'bold', minWidth: '80px', whiteSpace: 'nowrap', flexShrink: 0 }}>地址：</span>
              <input 
                value={props.customer_address}
                onChange={(e) => setProps(prev => ({ ...prev, customer_address: e.target.value }))}
                className="bg-transparent border-none outline-none w-full focus:border-b focus:border-blue-300 focus:bg-blue-50/30"
                style={{ font: 'inherit', color: 'inherit', padding: 0, borderBottom: '1px solid #e5e7eb' }}
              />
            </div>
            <div style={{ display: 'flex', marginBottom: '8px' }}>
              <span style={{ fontWeight: 'bold', minWidth: '80px', whiteSpace: 'nowrap', flexShrink: 0 }}>電話：</span>
              <input 
                value={props.customer_phone}
                onChange={(e) => setProps(prev => ({ ...prev, customer_phone: e.target.value }))}
                className="bg-transparent border-none outline-none w-full focus:border-b focus:border-blue-300 focus:bg-blue-50/30"
                style={{ font: 'inherit', color: 'inherit', padding: 0, borderBottom: '1px solid #e5e7eb' }}
              />
            </div>
          </div>
          <div>
            <div style={{ display: 'flex', marginBottom: '8px' }}>
              <span style={{ fontWeight: 'bold', minWidth: '100px', whiteSpace: 'nowrap', flexShrink: 0 }}>報價編號：</span>
              <input 
                value={props.quotation_number}
                onChange={(e) => setProps(prev => ({ ...prev, quotation_number: e.target.value }))}
                className="bg-transparent border-none outline-none w-full focus:border-b focus:border-blue-300 focus:bg-blue-50/30"
                style={{ font: 'inherit', color: 'inherit', padding: 0, borderBottom: '1px solid #e5e7eb' }}
              />
            </div>
            <div style={{ display: 'flex', marginBottom: '8px' }}>
              <span style={{ fontWeight: 'bold', minWidth: '100px', whiteSpace: 'nowrap', flexShrink: 0 }}>日期：</span>
              <input 
                value={props.quotation_date}
                onChange={(e) => setProps(prev => ({ ...prev, quotation_date: e.target.value }))}
                className="bg-transparent border-none outline-none w-full focus:border-b focus:border-blue-300 focus:bg-blue-50/30"
                style={{ font: 'inherit', color: 'inherit', padding: 0, borderBottom: '1px solid #e5e7eb' }}
              />
            </div>
          </div>
        </div>

        <div style={{ marginBottom: '20px' }}>
          <div style={{ display: 'flex', alignItems: 'center' }}>
            <span style={{ fontWeight: 'bold', minWidth: '100px', whiteSpace: 'nowrap', flexShrink: 0 }}>項目名稱：</span>
            <input 
              value={props.project_name}
              onChange={(e) => setProps(prev => ({ ...prev, project_name: e.target.value }))}
              className="bg-transparent border-none outline-none w-full focus:border-b focus:border-blue-300 focus:bg-blue-50/30"
              style={{ font: 'inherit', color: 'inherit', padding: 0, borderBottom: '1px solid #e5e7eb', fontSize: '14px' }}
            />
          </div>
        </div>
      </section>

      <section className="quotation-table mb-6">
        <table style={{ tableLayout: "fixed",  width: '100%', borderCollapse: 'collapse', marginBottom: '30px' }}>
          <thead>
            <tr style={{ backgroundColor: '#f9fafb' }}>
              <th className="w-[8%]" style={{ border: '2px solid #d1d5db', padding: '12px 8px', fontSize: '11px', fontWeight: 'bold', textAlign: 'center' }}>序號</th>
              <th className="w-[30%]" style={{ border: '2px solid #d1d5db', padding: '12px 8px', fontSize: '11px', fontWeight: 'bold', textAlign: 'center' }}>內容</th>
              <th className="w-[10%]" style={{ border: '2px solid #d1d5db', padding: '12px 8px', fontSize: '11px', fontWeight: 'bold', textAlign: 'center' }}>數量</th>
              <th className="w-[10%]" style={{ border: '2px solid #d1d5db', padding: '12px 8px', fontSize: '11px', fontWeight: 'bold', textAlign: 'center' }}>單位</th>
              <th className="w-[15%]" style={{ border: '2px solid #d1d5db', padding: '12px 8px', fontSize: '11px', fontWeight: 'bold', textAlign: 'center' }}>單價（澳門元）</th>
              <th className="w-[12%]" style={{ border: '2px solid #d1d5db', padding: '12px 8px', fontSize: '11px', fontWeight: 'bold', textAlign: 'center' }}>折扣</th>
              <th className="w-[15%]" style={{ border: '2px solid #d1d5db', padding: '12px 8px', fontSize: '11px', fontWeight: 'bold', textAlign: 'center' }}>小計（澳門元）</th>
            </tr>
          </thead>
          <tbody>
            {props.items.map((item, index) => (
              <tr key={item.id || index}>
                <td className="w-[8%]" style={{ border: '1px solid #e5e7eb', padding: '10px 8px', fontSize: '10px', textAlign: 'center' }}>
                  {index + 1}
                </td>
                <td className="w-[30%]" style={{ border: '1px solid #e5e7eb', padding: '10px 8px', fontSize: '10px' }}>
                  <textarea
                    value={item.description}
                    onChange={(e) => updateItem(index, 'description', e.target.value)}
                    className="bg-transparent border-none outline-none w-full focus:border-b focus:border-blue-300 focus:bg-blue-50/30 resize-none"
                    style={{ font: 'inherit', color: 'inherit', padding: 0, fontSize: '10px' }}
                    rows={Math.max(1, (item.description || '').split('\n').length)}
                  />
                </td>
                <td className="w-[10%]" style={{ border: '1px solid #e5e7eb', padding: '10px 8px', fontSize: '10px', textAlign: 'center' }}>
                  <input 
                    type="number"
                    value={item.quantity}
                    onChange={(e) => updateItem(index, 'quantity', e.target.value)}
                    className="bg-transparent border-none outline-none w-full focus:border-b focus:border-blue-300 focus:bg-blue-50/30"
                    style={{ font: 'inherit', color: 'inherit', padding: 0, textAlign: 'center', fontSize: '10px' }}
                  />
                </td>
                <td className="w-[10%]" style={{ border: '1px solid #e5e7eb', padding: '10px 8px', fontSize: '10px', textAlign: 'center' }}>
                  <input 
                    value={item.unit}
                    onChange={(e) => updateItem(index, 'unit', e.target.value)}
                    className="bg-transparent border-none outline-none w-full focus:border-b focus:border-blue-300 focus:bg-blue-50/30"
                    style={{ font: 'inherit', color: 'inherit', padding: 0, textAlign: 'center', fontSize: '10px' }}
                  />
                </td>
                <td className="w-[15%]" style={{ border: '1px solid #e5e7eb', padding: '10px 8px', fontSize: '10px', textAlign: 'right' }}>
                  <input 
                    type="number"
                    value={item.unit_price}
                    onChange={(e) => updateItem(index, 'unit_price', e.target.value)}
                    className="bg-transparent border-none outline-none w-full focus:border-b focus:border-blue-300 focus:bg-blue-50/30"
                    style={{ font: 'inherit', color: 'inherit', padding: 0, textAlign: 'right', fontSize: '10px' }}
                  />
                </td>
                <td className="w-[12%]" style={{ border: '1px solid #e5e7eb', padding: '10px 8px', fontSize: '10px', textAlign: 'right' }}>
                  <input 
                    type="number"
                    value={item.discount}
                    onChange={(e) => updateItem(index, 'discount', e.target.value)}
                    className="bg-transparent border-none outline-none w-full focus:border-b focus:border-blue-300 focus:bg-blue-50/30"
                    style={{ font: 'inherit', color: 'inherit', padding: 0, textAlign: 'right', fontSize: '10px' }}
                  />
                </td>
                <td className="w-[15%]" style={{ border: '1px solid #e5e7eb', padding: '10px 8px', fontSize: '10px', textAlign: 'right' }}>
                  {((parseFloat(item.quantity) || 0) * (parseFloat(item.unit_price) || 0) - (parseFloat(item.discount) || 0)).toFixed(2)}
                </td>
                {props.interactive && (
                  <td style={{ border: '1px solid #e5e7eb', padding: '10px 8px', textAlign: 'center' }}>
                    <button
                      onClick={() => deleteItem(index)}
                      className="text-red-500 hover:text-red-700"
                      style={{ background: 'none', border: 'none', cursor: 'pointer', fontSize: '16px' }}
                    >
                      ×
                    </button>
                  </td>
                )}
              </tr>
            ))}
          </tbody>
        </table>

        {props.interactive && (
          <button
            onClick={addItem}
            className="mb-4 px-4 py-2 bg-blue-500 text-white rounded hover:bg-blue-600"
          >
            Add Item
          </button>
        )}

        <div style={{ display: 'flex', justifyContent: 'flex-end', marginBottom: '30px' }}>
          <div style={{ display: 'flex', alignItems: 'center', fontSize: '14px', fontWeight: 'bold' }}>
            <span style={{ marginRight: '20px' }}>總金額（澳門元）：</span>
            <span style={{ borderBottom: '2px solid #374151', padding: '5px', textAlign: 'right', fontSize: '14px', fontWeight: 'bold', minWidth: '120px' }}>
              {calculateTotal().toFixed(2)}
            </span>
          </div>
        </div>
      </section>

      <section className="remarks mb-6">
        <div style={{ fontWeight: 'bold', marginBottom: '10px' }}>備註：</div>
        <textarea
          value={props.remarks || ""}
          onChange={(e) => setProps(prev => ({ ...prev, remarks: e.target.value }))}
          className="bg-transparent border outline-none w-full focus:border-blue-300 focus:bg-blue-50/30 resize-none"
          style={{ font: 'inherit', color: 'inherit', padding: '10px', minHeight: '60px', whiteSpace: 'pre-wrap', border: '1px solid #e5e7eb' }}
          rows={Math.max(3, (props.remarks || '').split('\n').length)}
        />
      </section>

      <footer className="mt-8 pt-4">
        <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: '40px', marginTop: '50px' }}>
          <div data-layout-id="customer_signature_block">
            <div data-layout-id="customer_signature" style={{ marginBottom: '5px' }}>
              <SignatureField fieldKey="customer_signature" label="Customer Signature" props={props} setProps={setProps}  />
            </div>
            <div data-layout-id="customer_line" style={{ borderBottom: '1px solid #000', marginBottom: '5px', height: '1px' }}></div>
            <div data-layout-id="customer_label" style={{ textAlign: 'center', fontSize: '11px' }}>
              <input 
                value={props.customer_signer || '客戶簽名 Customer Signature'}
                onChange={(e) => setProps(prev => ({ ...prev, customer_signer: e.target.value }))}
                className="bg-transparent border-none outline-none focus:border-b focus:border-blue-300 focus:bg-blue-50/30"
                style={{ font: 'inherit', color: 'inherit', padding: 0, width: '100%', textAlign: 'center' }}
              />
            </div>
            <div data-layout-id="customer_date" style={{ textAlign: 'center', fontSize: '10px', marginTop: '10px' }}>
              日期 Date: 
              <input 
                value={props.customer_signature_date}
                onChange={(e) => setProps(prev => ({ ...prev, customer_signature_date: e.target.value }))}
                className="bg-transparent border-none outline-none focus:border-b focus:border-blue-300 focus:bg-blue-50/30 ml-2"
                style={{ font: 'inherit', color: 'inherit', padding: 0, borderBottom: '1px solid #000', width: '100px' }}
              />
            </div>
          </div>
          <div data-layout-id="company_signature_block">
            <div data-layout-id="company_signature" style={{ marginBottom: '5px' }}>
              <SignatureField fieldKey="company_signature" label="Company Representative" props={props} setProps={setProps}  />
            </div>
            <div data-layout-id="company_line" style={{ borderBottom: '1px solid #000', marginBottom: '5px', height: '1px' }}></div>
            <div data-layout-id="company_label" style={{ textAlign: 'center', fontSize: '11px' }}>
              <input 
                value={props.company_signer || '公司代表 Company Representative'}
                onChange={(e) => setProps(prev => ({ ...prev, company_signer: e.target.value }))}
                className="bg-transparent border-none outline-none focus:border-b focus:border-blue-300 focus:bg-blue-50/30"
                style={{ font: 'inherit', color: 'inherit', padding: 0, width: '100%', textAlign: 'center' }}
              />
            </div>
            <div data-layout-id="company_date" style={{ textAlign: 'center', fontSize: '10px', marginTop: '10px' }}>
              日期 Date: 
              <input 
                value={props.company_signature_date}
                onChange={(e) => setProps(prev => ({ ...prev, company_signature_date: e.target.value }))}
                className="bg-transparent border-none outline-none focus:border-b focus:border-blue-300 focus:bg-blue-50/30 ml-2"
                style={{ font: 'inherit', color: 'inherit', padding: 0, borderBottom: '1px solid #000', width: '100px' }}
              />
            </div>
          </div>
        </div>
      
        <div data-layout-id="footer_contact" style={{ marginTop: "24px", paddingTop: "16px", borderTop: "1px solid #e5e7eb", display: "flex", justifyContent: "center", gap: "32px", fontSize: "10px", color: "#6b7280", flexWrap: "wrap" }}>
          <span>地址：澳門宋玉生廣場180號東南亞商業中心4樓A</span>
          <span>電話：(853)28530688</span>
          <span>Email：chunpak.consultancy@gmail.com</span>
        </div>
      </footer>
    </div>
  );
};

