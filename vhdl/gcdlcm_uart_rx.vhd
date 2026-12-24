-- gcdlcm_uart_rx.vhd
-- Modul RX UART untuk GCD-LCM Machine
-- Derived from EL2102 PSisDig Modul 4

library ieee;
use ieee.std_logic_1164.all;

entity gcdlcm_uart_rx is
    port(
        i_BAUD_SEL      : in std_logic_vector(1 downto 0);
        i_CLOCK         : in std_logic;
        i_RX            : in std_logic;
        i_RST           : in std_logic;
        o_DATA          : out std_logic_vector(7 downto 0);
        o_VALID         : out std_logic;
        o_sig_CRRP_DATA : out std_logic;
        o_BUSY          : out std_logic
    );
end gcdlcm_uart_rx;

architecture behavior of gcdlcm_uart_rx is
    constant C_CLOCK_FREQ_HZ   : integer := 50000000;
    constant C_OVERSAMPLE_RATE : integer := 16;

    function baud_rate(sel : std_logic_vector(1 downto 0)) return integer is
    begin
        case sel is
            when "00" => return 9600;
            when "01" => return 38400;
            when "10" => return 115200;
            when "11" => return 921600;
            when others => return 9600;
        end case;
    end function;

    signal sample_phase     : integer range 0 to C_CLOCK_FREQ_HZ - 1 := 0;
    signal active_baud      : integer range 9600 to 921600 := 9600;
    signal oversample_count : integer range 0 to C_OVERSAMPLE_RATE - 1 := 0;
    signal rx_meta          : std_logic := '1';
    signal rx_sync          : std_logic := '1';
    signal bit_index        : integer range 0 to 9 := 0;
    signal data_buffer      : std_logic_vector(7 downto 0) := (others => '0');
    signal receiving        : std_logic := '0';
begin
    process(i_CLOCK)
    begin
        if rising_edge(i_CLOCK) then
            rx_meta <= i_RX;
            rx_sync <= rx_meta;
            o_VALID <= '0';
            o_sig_CRRP_DATA <= '0';

            if i_RST = '1' then
                sample_phase <= 0;
                oversample_count <= 0;
                bit_index <= 0;
                data_buffer <= (others => '0');
                receiving <= '0';
                o_DATA <= (others => '0');
                o_BUSY <= '0';
            elsif receiving = '0' then
                if rx_sync = '0' then
                    sample_phase <= 0;
                    active_baud <= baud_rate(i_BAUD_SEL);
                    oversample_count <= 0;
                    bit_index <= 0;
                    receiving <= '1';
                    o_BUSY <= '1';
                end if;
            else
                if sample_phase + active_baud * C_OVERSAMPLE_RATE >= C_CLOCK_FREQ_HZ then
                    sample_phase <= sample_phase + active_baud * C_OVERSAMPLE_RATE - C_CLOCK_FREQ_HZ;

                    if oversample_count < C_OVERSAMPLE_RATE - 1 then
                        oversample_count <= oversample_count + 1;
                    else
                        oversample_count <= 0;
                    end if;

                    if oversample_count = C_OVERSAMPLE_RATE / 2 - 1 then
                        if bit_index = 0 then
                            if rx_sync = '0' then
                                bit_index <= 1;
                            else
                                o_sig_CRRP_DATA <= '1';
                                receiving <= '0';
                                o_BUSY <= '0';
                            end if;
                        elsif bit_index <= 8 then
                            data_buffer(bit_index - 1) <= rx_sync;
                            bit_index <= bit_index + 1;
                        else
                            if rx_sync = '1' then
                                o_DATA <= data_buffer;
                                o_VALID <= '1';
                            else
                                o_sig_CRRP_DATA <= '1';
                            end if;
                            receiving <= '0';
                            o_BUSY <= '0';
                        end if;
                    end if;
                else
                    sample_phase <= sample_phase + active_baud * C_OVERSAMPLE_RATE;
                end if;
            end if;
        end if;
    end process;
end behavior;
