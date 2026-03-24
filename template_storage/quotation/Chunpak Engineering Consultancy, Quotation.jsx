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
      }],
    }));
  };

  const deleteItem = (index) => {
    setProps(prev => ({
      ...prev,
      items: prev.items.filter((_, i) => i !== index),
    }));
  };

  const updateItem = (index, field, value) => {
    setProps(prev => ({
      ...prev,
      items: prev.items.map((item, i) =>
        i === index ? { ...item, [field]: value } : item
      ),
    }));
  };

  const total = props.items.reduce((sum, item) => sum + (item.quantity * item.unit_price), 0);

  return (
    <div className="relative w-full font-sans text-sm pb-20">
      <header className="mb-8">
        <div className="text-center">
          <h1 className="text-3xl tracking-wider mb-1" style={{ color: '#8B1E1E', fontWeight: 700, fontSize: '30px', letterSpacing: '2px', textAlign: 'center' }}>
            浚珀工程顧問有限公司
          </h1>
          <p className="text-base tracking-wide" style={{ fontWeight: 600, fontSize: '16px', letterSpacing: '1px', textAlign: 'center' }}>
            CHUNPAK ENGINEERING CONSULTANCY, LTD.
          </p>
        </div>
      </header>

      <section className="meta-info mb-8">
        <div className="flex justify-between">
          <div className="space-y-1">
            <div style={{ display: 'flex' }}>
              <span style={{ whiteSpace: 'nowrap', flexShrink: 0 }} className="w-12">客戶：</span>
              <input
                value={props.customer_name}
                onChange={(e) => setProps(prev => ({ ...prev, customer_name: e.target.value }))}
                className="bg-transparent border-none outline-none w-full focus:border-b focus:border-blue-300 focus:bg-blue-50/30"
                style={{ font: 'inherit', color: 'inherit', padding: 0 }}
              />
            </div>
            <div style={{ display: 'flex' }}>
              <span style={{ whiteSpace: 'nowrap', flexShrink: 0 }} className="w-12">地址：</span>
              <input
                value={props.customer_address}
                onChange={(e) => setProps(prev => ({ ...prev, customer_address: e.target.value }))}
                className="bg-transparent border-none outline-none w-full focus:border-b focus:border-blue-300 focus:bg-blue-50/30"
                style={{ font: 'inherit', color: 'inherit', padding: 0, whiteSpace: 'pre-wrap' }}
              />
            </div>
          </div>
          <div className="space-y-1 text-right">
            <div className="flex justify-end">
              <span style={{ whiteSpace: 'nowrap', flexShrink: 0 }} className="mr-2">編號：</span>
              <input
                value={props.quotation_number}
                onChange={(e) => setProps(prev => ({ ...prev, quotation_number: e.target.value }))}
                className="bg-transparent border-none outline-none w-full focus:border-b focus:border-blue-300 focus:bg-blue-50/30"
                style={{ font: 'inherit', color: 'inherit', padding: 0 }}
              />
            </div>
            <div className="flex justify-end">
              <span style={{ whiteSpace: 'nowrap', flexShrink: 0 }} className="mr-2">日期：</span>
              <input
                value={props.date}
                onChange={(e) => setProps(prev => ({ ...prev, date: e.target.value }))}
                className="bg-transparent border-none outline-none w-full focus:border-b focus:border-blue-300 focus:bg-blue-50/30"
                style={{ font: 'inherit', color: 'inherit', padding: 0 }}
              />
            </div>
          </div>
        </div>
      </section>

      <div className="text-center mb-6">
        <h2 className="text-2xl" style={{ fontWeight: 700, fontSize: '24px', textAlign: 'center' }}>報價單 Quotation</h2>
      </div>

      <div className="mb-4">
        <span className="font-normal">項目名稱：</span>
        <input
          value={props.project_name}
          onChange={(e) => setProps(prev => ({ ...prev, project_name: e.target.value }))}
          className="bg-transparent border-none outline-none focus:border-b focus:border-blue-300 focus:bg-blue-50/30"
          style={{ font: 'inherit', color: 'inherit', padding: 0 }}
        />
      </div>

      <section className="quotation-table mb-6">
        <table className="w-full border border-black border-collapse" style={{ tableLayout: "fixed" }}>
          <thead>
            <tr className="border-b border-black">
              <th className="w-[7%] border-r border-black text-center py-2" style={{ fontWeight: 700, textAlign: 'center' }}>序號</th>
              <th className="w-[43%] border-r border-black text-center py-2" style={{ fontWeight: 700, textAlign: 'center' }}>內容</th>
              <th className="w-[10%] border-r border-black text-center py-2" style={{ fontWeight: 700, textAlign: 'center' }}>數量</th>
              <th className="w-[10%] border-r border-black text-center py-2" style={{ fontWeight: 700, textAlign: 'center' }}>單位</th>
              <th className="w-[15%] border-r border-black text-center py-2" style={{ fontWeight: 700, textAlign: 'center' }}>單價（澳門元）</th>
              <th className="w-[15%] text-center py-2" style={{ fontWeight: 700, textAlign: 'center' }}>小計（澳門元）</th>
              {props.interactive && <th className="w-[5%] text-center py-2"></th>}
            </tr>
          </thead>
          <tbody>
            {props.items.map((item, index) => (
              <tr key={item.id || index} className="border-b border-black">
                <td className="w-[7%] border-r border-black text-center py-4">{index + 1}</td>
                <td className="w-[43%] border-r border-black py-4">
                  <textarea
                    value={item.description}
                    onChange={(e) => updateItem(index, 'description', e.target.value)}
                    className="bg-transparent border-none outline-none w-full resize-none focus:border-b focus:border-blue-300 focus:bg-blue-50/30"
                    style={{ font: 'inherit', color: 'inherit', padding: 0 }}
                    rows={Math.max(1, (item.description || '').split('\n').length)}
                  />
                </td>
                <td className="w-[10%] border-r border-black text-center py-4">
                  <input
                    type="number"
                    value={item.quantity}
                    onChange={(e) => updateItem(index, 'quantity', parseFloat(e.target.value) || 0)}
                    className="bg-transparent border-none outline-none w-full text-center focus:border-b focus:border-blue-300 focus:bg-blue-50/30"
                    style={{ font: 'inherit', color: 'inherit', padding: 0 }}
                  />
                </td>
                <td className="w-[10%] border-r border-black text-center py-4">
                  <input
                    value={item.unit}
                    onChange={(e) => updateItem(index, 'unit', e.target.value)}
                    className="bg-transparent border-none outline-none w-full text-center focus:border-b focus:border-blue-300 focus:bg-blue-50/30"
                    style={{ font: 'inherit', color: 'inherit', padding: 0 }}
                  />
                </td>
                <td className="w-[15%] border-r border-black text-right py-4">
                  <input
                    type="number"
                    step="0.01"
                    value={item.unit_price}
                    onChange={(e) => updateItem(index, 'unit_price', parseFloat(e.target.value) || 0)}
                    className="bg-transparent border-none outline-none w-full text-right focus:border-b focus:border-blue-300 focus:bg-blue-50/30"
                    style={{ font: 'inherit', color: 'inherit', padding: 0 }}
                  />
                </td>
                <td className="w-[15%] text-right py-4">
                  {formatCurrency((item.quantity * item.unit_price))}
                </td>
                {props.interactive && (
                  <td className="w-[5%] text-center py-4">
                    <button
                      onClick={() => deleteItem(index)}
                      className="text-red-500 hover:text-red-700 font-bold"
                    >
                      ×
                    </button>
                  </td>
                )}
              </tr>
            ))}
            <tr>
              <td colSpan={5} className="text-right py-4 pr-4" style={{ fontWeight: 700, textAlign: 'right' }}>
                總金額（澳門元）：
              </td>
              <td className="text-right py-4" style={{ fontWeight: 700 }}>
                {formatCurrency(total)}
              </td>
              {props.interactive && <td></td>}
            </tr>
          </tbody>
        </table>
        {props.interactive && (
          <button
            onClick={addItem}
            className="mt-4 px-4 py-2 bg-blue-500 text-white rounded hover:bg-blue-600"
          >
            Add Item
          </button>
        )}
      </section>

      <section className="remarks mb-12">
        <p className="mb-2" style={{ fontWeight: 700 }}>備註：</p>
        <textarea
          value={props.remarks || ""}
          onChange={(e) => setProps(prev => ({ ...prev, remarks: e.target.value }))}
          className="w-full bg-transparent border-none outline-none resize-none focus:border focus:border-blue-300 focus:bg-blue-50/30"
          style={{ font: 'inherit', color: 'inherit', padding: 0, whiteSpace: 'pre-wrap' }}
          rows={Math.max(4, (props.remarks || '').split('\n').length)}
        />
      </section>

      <footer className="mt-8 pt-4">
        <div className="flex justify-between items-start mt-16">
          <div className="w-1/2 pr-8" data-layout-id="customer_section">
            <p className="mb-8" data-layout-id="customer_label" style={{ fontWeight: 'normal' }}>客戶簽署</p>
            <div data-layout-id="customer_signature">
              <SignatureField fieldKey="customer_signature" label="" props={props} setProps={setProps}  />
            </div>
            <div className="space-y-2 mt-4">
              <div className="flex" data-layout-id="customer_name">
                <span style={{ whiteSpace: 'nowrap', flexShrink: 0, fontWeight: 'normal' }} className="w-12">姓名：</span>
                <input
                  value={props.customer_signature}
                  onChange={(e) => setProps(prev => ({ ...prev, customer_signature: e.target.value }))}
                  className="bg-transparent border-none outline-none w-full focus:border-b focus:border-blue-300 focus:bg-blue-50/30"
                  style={{ font: 'inherit', color: 'inherit', padding: 0 }}
                />
              </div>
              <div className="flex" data-layout-id="customer_date">
                <span style={{ whiteSpace: 'nowrap', flexShrink: 0, fontWeight: 'normal' }} className="w-12">日期：</span>
                <input
                  value={props.customer_sign_date}
                  onChange={(e) => setProps(prev => ({ ...prev, customer_sign_date: e.target.value }))}
                  className="bg-transparent border-none outline-none w-full focus:border-b focus:border-blue-300 focus:bg-blue-50/30"
                  style={{ font: 'inherit', color: 'inherit', padding: 0 }}
                />
              </div>
            </div>
          </div>

          <div className="w-1/2 pl-8" data-layout-id="company_section">
            <div className="mb-8"></div>
          <SignatureField fieldKey="authorized_signature" label="" props={props} setProps={setProps}  />
          
            <div className="space-y-2">
              <div className="flex" data-layout-id="company_name">
                <span style={{ whiteSpace: 'nowrap', flexShrink: 0, fontWeight: 'normal' }} className="w-12">姓名：</span>
                <input
                  value={props.company_signer_name}
                  onChange={(e) => setProps(prev => ({ ...prev, company_signer_name: e.target.value }))}
                  className="bg-transparent border-none outline-none w-full focus:border-b focus:border-blue-300 focus:bg-blue-50/30"
                  style={{ font: 'inherit', color: 'inherit', padding: 0 }}
                />
              </div>
              <div className="flex" data-layout-id="company_date">
                <span style={{ whiteSpace: 'nowrap', flexShrink: 0, fontWeight: 'normal' }} className="w-12">日期：</span>
                <input
                  value={props.company_sign_date}
                  onChange={(e) => setProps(prev => ({ ...prev, company_sign_date: e.target.value }))}
                  className="bg-transparent border-none outline-none w-full focus:border-b focus:border-blue-300 focus:bg-blue-50/30"
                  style={{ font: 'inherit', color: 'inherit', padding: 0 }}
                />
              </div>
            </div>
          </div>
        </div>

        <div className="mt-16 pt-4 text-xs flex justify-center gap-8" data-layout-id="footer_contact">
          <div className="flex items-center">
            <span style={{ whiteSpace: 'nowrap', flexShrink: 0 }}>地址：</span>
            <input
              value={props.company_address}
              onChange={(e) => setProps(prev => ({ ...prev, company_address: e.target.value }))}
              className="bg-transparent border-none outline-none focus:border-b focus:border-blue-300 focus:bg-blue-50/30"
              style={{ font: 'inherit', color: 'inherit', padding: 0, width: ((props.company_address || '').length + 2) + 'em' }}
            />
          </div>
          <div className="flex items-center">
            <span style={{ whiteSpace: 'nowrap', flexShrink: 0 }}>電話：</span>
            <input
              value={props.company_phone}
              onChange={(e) => setProps(prev => ({ ...prev, company_phone: e.target.value }))}
              className="bg-transparent border-none outline-none focus:border-b focus:border-blue-300 focus:bg-blue-50/30"
              style={{ font: 'inherit', color: 'inherit', padding: 0, width: ((props.company_phone || '').length + 2) + 'em' }}
            />
          </div>
          <div className="flex items-center">
            <span style={{ whiteSpace: 'nowrap', flexShrink: 0 }}>email:</span>
            <input
              value={props.company_email}
              onChange={(e) => setProps(prev => ({ ...prev, company_email: e.target.value }))}
              className="bg-transparent border-none outline-none focus:border-b focus:border-blue-300 focus:bg-blue-50/30"
              style={{ font: 'inherit', color: 'inherit', padding: 0, width: ((props.company_email || '').length + 2) + 'em' }}
            />
          </div>
        </div>
      </footer>
    </div>
  );
};

