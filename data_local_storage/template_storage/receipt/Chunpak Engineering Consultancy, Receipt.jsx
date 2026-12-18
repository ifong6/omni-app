const Template = ({ props, setProps }) => {
  const formatCurrency = (amount) => {
    const num = Number(amount);
    if (isNaN(num)) return '—';
    return '$' + num.toLocaleString('en-US', { minimumFractionDigits: 2, maximumFractionDigits: 2 });
  };
  return (
    <div className="relative w-full font-sans text-sm pb-20">
      {/* First Receipt Copy */}
      <div className="mb-24">
        {/* Company Header */}
        <header className="mb-6">
          <div className="text-center mb-6 mt-0">
            <h1 className="mb-1 mt-0" style={{ fontWeight: 700, fontSize: '26px', letterSpacing: '3.9px', textAlign: 'center' }}>浚珀工程顧問有限公司</h1>
            <p className="mb-2 mt-0" style={{ fontWeight: 700, fontSize: '13px', textAlign: 'center' }}>CHUNPAK ENGINEERING CONSULTANCY, LTD.</p>
            <p className="text-xs mt-0" style={{ fontSize: '12px', textAlign: 'center' }}>聯絡電話：(853)2853 0688 &nbsp;&nbsp; email：chunpak.consultancy@gmail.com</p>
          </div>
        </header>
        
        {/* Document Title */}
        <h2 className="text-center mb-8 mt-0" style={{ fontWeight: 700, fontSize: '22px', textAlign: 'center' }}>收據</h2>
        
        <section className="meta-info mb-6">
          {/* Date Field */}
          <div className="flex justify-end mb-6 pr-4">
            <div className="flex items-baseline">
              <span className="text-base" style={{ fontSize: '16px', textAlign: 'right', whiteSpace: 'nowrap', flexShrink: 0 }}>日期：</span>
              <input
                value={props.date}
                onChange={(e) => setProps(prev => ({ ...prev, date: e.target.value }))}
                className="bg-transparent border-none outline-none inline-block border-b border-black w-36 text-center text-base py-1 ml-1 focus:border-b focus:border-blue-300 focus:bg-blue-50/30"
                style={{ font: 'inherit', color: 'inherit', padding: '4px 0' }}
              />
            </div>
          </div>
          
          {/* Main Content Fields */}
          <div className="space-y-5 px-2">
            {/* Received From */}
            <div className="flex items-baseline">
              <span className="text-base whitespace-nowrap" style={{ fontWeight: 700, fontSize: '16px', textAlign: 'left', whiteSpace: 'nowrap', flexShrink: 0 }}>茲收到：</span>
              <div className="flex-1 border-b border-black h-6 ml-1 flex items-end pb-0.5 text-base">
                <input
                  value={props.received_from}
                  onChange={(e) => setProps(prev => ({ ...prev, received_from: e.target.value }))}
                  className="bg-transparent border-none outline-none w-full focus:border-b focus:border-blue-300 focus:bg-blue-50/30"
                  style={{ font: 'inherit', color: 'inherit', padding: 0 }}
                />
              </div>
            </div>
            
            {/* Amount in Chinese */}
            <div className="flex items-baseline">
              <span className="text-base whitespace-nowrap" style={{ fontWeight: 700, fontSize: '16px', textAlign: 'left', whiteSpace: 'nowrap', flexShrink: 0 }}>金額：</span>
              <div className="flex-1 border-b border-black h-6 ml-1 flex items-end pb-0.5 text-base">
                <input
                  value={props.amount_chinese}
                  onChange={(e) => setProps(prev => ({ ...prev, amount_chinese: e.target.value }))}
                  className="bg-transparent border-none outline-none w-full focus:border-b focus:border-blue-300 focus:bg-blue-50/30"
                  style={{ font: 'inherit', color: 'inherit', padding: 0 }}
                />
              </div>
            </div>
            
            {/* Invoice Details - Indented Section */}
            <div className="pl-16 space-y-3 py-2">
              <div className="flex items-baseline">
                <span className="text-base whitespace-nowrap" style={{ fontSize: '16px', textAlign: 'left', whiteSpace: 'nowrap', flexShrink: 0 }}>發票號：</span>
                <input
                  value={props.invoice_number}
                  onChange={(e) => setProps(prev => ({ ...prev, invoice_number: e.target.value }))}
                  className="bg-transparent border-none outline-none text-base ml-1 focus:border-b focus:border-blue-300 focus:bg-blue-50/30"
                  style={{ font: 'inherit', color: 'inherit', padding: 0 }}
                />
              </div>
              <div className="flex items-baseline">
                <span className="text-base whitespace-nowrap" style={{ fontWeight: 700, fontSize: '16px', textAlign: 'left', whiteSpace: 'nowrap', flexShrink: 0 }}>繳付：</span>
                <div className="flex-1 border-b border-black h-6 ml-1 flex items-end pb-0.5 text-base">
                  <input
                    value={props.payment_for}
                    onChange={(e) => setProps(prev => ({ ...prev, payment_for: e.target.value }))}
                    className="bg-transparent border-none outline-none w-full focus:border-b focus:border-blue-300 focus:bg-blue-50/30"
                    style={{ font: 'inherit', color: 'inherit', padding: 0 }}
                  />
                </div>
              </div>
            </div>
            
            {/* Amount in Numbers */}
            <div className="flex items-baseline pt-4">
              <span className="text-lg whitespace-nowrap" style={{ fontWeight: 700, fontSize: '18px', textAlign: 'left', whiteSpace: 'nowrap', flexShrink: 0 }}>MOP：</span>
              <div className="w-44 border-b border-black h-7 ml-1 flex items-end pb-0.5 text-lg">
                <input
                  value={props.amount_mop}
                  onChange={(e) => setProps(prev => ({ ...prev, amount_mop: e.target.value }))}
                  className="bg-transparent border-none outline-none w-full focus:border-b focus:border-blue-300 focus:bg-blue-50/30"
                  style={{ font: 'inherit', color: 'inherit', padding: 0 }}
                />
              </div>
            </div>
            
            {/* Bank Name */}
            <div className="flex items-baseline">
              <span className="text-base whitespace-nowrap" style={{ fontWeight: 700, fontSize: '16px', textAlign: 'left', whiteSpace: 'nowrap', flexShrink: 0 }}>付款銀行：</span>
              <div className="w-56 border-b border-black h-6 ml-1 flex items-end pb-0.5 text-base">
                <input
                  value={props.bank_name}
                  onChange={(e) => setProps(prev => ({ ...prev, bank_name: e.target.value }))}
                  className="bg-transparent border-none outline-none w-full focus:border-b focus:border-blue-300 focus:bg-blue-50/30"
                  style={{ font: 'inherit', color: 'inherit', padding: 0 }}
                />
              </div>
            </div>
            
            {/* Check Number and Signature Line */}
            <div className="flex items-baseline">
              <span className="text-base whitespace-nowrap" style={{ fontWeight: 700, fontSize: '16px', textAlign: 'left', whiteSpace: 'nowrap', flexShrink: 0 }}>支票/轉賬：</span>
              <div className="w-32 border-b border-black h-6 ml-1 flex items-end pb-0.5 text-base mr-8">
                <input
                  value={props.check_number}
                  onChange={(e) => setProps(prev => ({ ...prev, check_number: e.target.value }))}
                  className="bg-transparent border-none outline-none w-full focus:border-b focus:border-blue-300 focus:bg-blue-50/30"
                  style={{ font: 'inherit', color: 'inherit', padding: 0 }}
                />
              </div>
              <div className="flex-1 border-b border-black h-6"></div>
            </div>
          </div>
        </section>
      </div>
      
      {/* Second Receipt Copy - Identical */}
      <div>
        {/* Company Header */}
        <header className="mb-6">
          <div className="text-center mb-6 mt-0">
            <h1 className="mb-1 mt-0" style={{ fontWeight: 700, fontSize: '26px', letterSpacing: '3.9px', textAlign: 'center' }}>浚珀工程顧問有限公司</h1>
            <p className="mb-2 mt-0" style={{ fontWeight: 700, fontSize: '13px', textAlign: 'center' }}>CHUNPAK ENGINEERING CONSULTANCY, LTD.</p>
            <p className="text-xs mt-0" style={{ fontSize: '12px', textAlign: 'center' }}>聯絡電話：(853)2853 0688 &nbsp;&nbsp; email：chunpak.consultancy@gmail.com</p>
          </div>
        </header>
        
        {/* Document Title */}
        <h2 className="text-center mb-8 mt-0" style={{ fontWeight: 700, fontSize: '22px', textAlign: 'center' }}>收據</h2>
        
        <section className="meta-info mb-6">
          {/* Date Field */}
          <div className="flex justify-end mb-6 pr-4">
            <div className="flex items-baseline">
              <span className="text-base" style={{ fontSize: '16px', textAlign: 'right', whiteSpace: 'nowrap', flexShrink: 0 }}>日期：</span>
              <input
                value={props.date}
                onChange={(e) => setProps(prev => ({ ...prev, date: e.target.value }))}
                className="bg-transparent border-none outline-none inline-block border-b border-black w-36 text-center text-base py-1 ml-1 focus:border-b focus:border-blue-300 focus:bg-blue-50/30"
                style={{ font: 'inherit', color: 'inherit', padding: '4px 0' }}
              />
            </div>
          </div>
          
          {/* Main Content Fields */}
          <div className="space-y-5 px-2">
            {/* Received From */}
            <div className="flex items-baseline">
              <span className="text-base whitespace-nowrap" style={{ fontWeight: 700, fontSize: '16px', textAlign: 'left', whiteSpace: 'nowrap', flexShrink: 0 }}>茲收到：</span>
              <div className="flex-1 border-b border-black h-6 ml-1 flex items-end pb-0.5 text-base">
                <input
                  value={props.received_from}
                  onChange={(e) => setProps(prev => ({ ...prev, received_from: e.target.value }))}
                  className="bg-transparent border-none outline-none w-full focus:border-b focus:border-blue-300 focus:bg-blue-50/30"
                  style={{ font: 'inherit', color: 'inherit', padding: 0 }}
                />
              </div>
            </div>
            
            {/* Amount in Chinese */}
            <div className="flex items-baseline">
              <span className="text-base whitespace-nowrap" style={{ fontWeight: 700, fontSize: '16px', textAlign: 'left', whiteSpace: 'nowrap', flexShrink: 0 }}>金額：</span>
              <div className="flex-1 border-b border-black h-6 ml-1 flex items-end pb-0.5 text-base">
                <input
                  value={props.amount_chinese}
                  onChange={(e) => setProps(prev => ({ ...prev, amount_chinese: e.target.value }))}
                  className="bg-transparent border-none outline-none w-full focus:border-b focus:border-blue-300 focus:bg-blue-50/30"
                  style={{ font: 'inherit', color: 'inherit', padding: 0 }}
                />
              </div>
            </div>
            
            {/* Invoice Details - Indented Section */}
            <div className="pl-16 space-y-3 py-2">
              <div className="flex items-baseline">
                <span className="text-base whitespace-nowrap" style={{ fontSize: '16px', textAlign: 'left', whiteSpace: 'nowrap', flexShrink: 0 }}>發票號：</span>
                <input
                  value={props.invoice_number}
                  onChange={(e) => setProps(prev => ({ ...prev, invoice_number: e.target.value }))}
                  className="bg-transparent border-none outline-none text-base ml-1 focus:border-b focus:border-blue-300 focus:bg-blue-50/30"
                  style={{ font: 'inherit', color: 'inherit', padding: 0 }}
                />
              </div>
              <div className="flex items-baseline">
                <span className="text-base whitespace-nowrap" style={{ fontWeight: 700, fontSize: '16px', textAlign: 'left', whiteSpace: 'nowrap', flexShrink: 0 }}>繳付：</span>
                <div className="flex-1 border-b border-black h-6 ml-1 flex items-end pb-0.5 text-base">
                  <input
                    value={props.payment_for}
                    onChange={(e) => setProps(prev => ({ ...prev, payment_for: e.target.value }))}
                    className="bg-transparent border-none outline-none w-full focus:border-b focus:border-blue-300 focus:bg-blue-50/30"
                    style={{ font: 'inherit', color: 'inherit', padding: 0 }}
                  />
                </div>
              </div>
            </div>
            
            {/* Amount in Numbers */}
            <div className="flex items-baseline pt-4">
              <span className="text-lg whitespace-nowrap" style={{ fontWeight: 700, fontSize: '18px', textAlign: 'left', whiteSpace: 'nowrap', flexShrink: 0 }}>MOP：</span>
              <div className="w-44 border-b border-black h-7 ml-1 flex items-end pb-0.5 text-lg">
                <input
                  value={props.amount_mop}
                  onChange={(e) => setProps(prev => ({ ...prev, amount_mop: e.target.value }))}
                  className="bg-transparent border-none outline-none w-full focus:border-b focus:border-blue-300 focus:bg-blue-50/30"
                  style={{ font: 'inherit', color: 'inherit', padding: 0 }}
                />
              </div>
            </div>
            
            {/* Bank Name */}
            <div className="flex items-baseline">
              <span className="text-base whitespace-nowrap" style={{ fontWeight: 700, fontSize: '16px', textAlign: 'left', whiteSpace: 'nowrap', flexShrink: 0 }}>付款銀行：</span>
              <div className="w-56 border-b border-black h-6 ml-1 flex items-end pb-0.5 text-base">
                <input
                  value={props.bank_name}
                  onChange={(e) => setProps(prev => ({ ...prev, bank_name: e.target.value }))}
                  className="bg-transparent border-none outline-none w-full focus:border-b focus:border-blue-300 focus:bg-blue-50/30"
                  style={{ font: 'inherit', color: 'inherit', padding: 0 }}
                />
              </div>
            </div>
            
            {/* Check Number and Signature Line */}
            <div className="flex items-baseline">
              <span className="text-base whitespace-nowrap" style={{ fontWeight: 700, fontSize: '16px', textAlign: 'left', whiteSpace: 'nowrap', flexShrink: 0 }}>支票/轉賬：</span>
              <div className="w-32 border-b border-black h-6 ml-1 flex items-end pb-0.5 text-base mr-8">
                <input
                  value={props.check_number}
                  onChange={(e) => setProps(prev => ({ ...prev, check_number: e.target.value }))}
                  className="bg-transparent border-none outline-none w-full focus:border-b focus:border-blue-300 focus:bg-blue-50/30"
                  style={{ font: 'inherit', color: 'inherit', padding: 0 }}
                />
              </div>
              <div className="flex-1 border-b border-black h-6"></div>
            </div>
          </div>
        </section>
      </div>
    </div>
  );
};